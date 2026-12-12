package com.software.TPE.service;

import com.software.TPE.dto.*;
import com.software.TPE.exception.BadRequestException;
import com.software.TPE.exception.ResourceNotFoundException;
import com.software.TPE.exception.UnauthorizedException;
import com.software.TPE.model.User;
import com.software.TPE.model.UserAction;
import com.software.TPE.model.UserRole;
import com.software.TPE.model.UserStatus;
import com.software.TPE.repository.UserRepository;
import com.software.TPE.security.JwtTokenService;
import lombok.RequiredArgsConstructor;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

@Service
@RequiredArgsConstructor
public class UserService {

    private final UserRepository userRepository;
    private final PasswordEncoder passwordEncoder;

    // D-07: limitador de intentos de login en memoria, por instancia de la
    // aplicación (no compartido entre réplicas; ver riesgo residual en el README).
    // Campo no final con inicializador: Lombok @RequiredArgsConstructor no lo suma
    // al constructor de 2 argumentos que ya usan los tests existentes.
    private final Map<String, LoginAttemptState> loginAttempts = new ConcurrentHashMap<>();

    // Revisión PR #9 (Leonardo Reyes, punto 3): la IP del cliente se usa como parte
    // de la clave de bloqueo para que un atacante no pueda bloquear la cuenta de
    // otra persona fallando el login desde su propia IP. Las llamadas que no
    // informan IP (login(request) de un solo argumento, usado por las pruebas
    // existentes) comparten este valor fijo.
    private static final String DEFAULT_CLIENT_IP = "sin-ip";

    private static final class LoginAttemptState {
        private int failureCount;
        private LocalDateTime windowStart;
        private LocalDateTime lockedUntil;
    }

    private static int resolveMaxFailedAttempts() {
        String raw = System.getProperty("app.login.max-attempts");
        if (raw == null || raw.isBlank()) {
            raw = System.getenv("APP_LOGIN_MAX_ATTEMPTS");
        }
        return (raw == null || raw.isBlank()) ? 5 : Integer.parseInt(raw.trim());
    }

    private static long resolveLockMinutes() {
        String raw = System.getProperty("app.login.lock-minutes");
        if (raw == null || raw.isBlank()) {
            raw = System.getenv("APP_LOGIN_LOCK_MINUTES");
        }
        return (raw == null || raw.isBlank()) ? 15 : Long.parseLong(raw.trim());
    }

    public UserDto register(UserRegistrationRequest request) {
        String normalizedEmail = request.email().toLowerCase(Locale.ROOT);
        // D-14: mensaje neutro; no confirma si el correo ya existe (evita enumeración
        // de cuentas).
        userRepository.findByEmail(normalizedEmail).ifPresent(user -> {
            throw new BadRequestException("No se pudo completar el registro");
        });

        String newId = UUID.randomUUID().toString();
        LocalDateTime now = LocalDateTime.now();
        // D-16: el alta la hace la propia persona (el registro no requiere sesión),
        // así que el último cambio es suyo.
        User user = User.builder()
                .id(newId)
                .name(request.name())
                .email(normalizedEmail)
                .password(passwordEncoder.encode(request.password()))
                .role(UserRole.READER)
                .status(UserStatus.ACTIVE)
                .createdAt(now)
                .updatedAt(now)
                .updatedBy(newId)
                .build();

        User saved = userRepository.save(user);
        return toDto(saved);
    }

    public LoginResponse login(LoginRequest request) {
        return login(request, DEFAULT_CLIENT_IP);
    }

    public LoginResponse login(LoginRequest request, String clientIp) {
        String normalizedEmail = request.email().toLowerCase(Locale.ROOT);
        String attemptKey = buildAttemptKey(normalizedEmail, clientIp);

        // D-07: si la cuenta está bloqueada por intentos fallidos repetidos, se
        // rechaza de inmediato, incluso con la contraseña correcta.
        checkNotLocked(attemptKey);

        // Revisión PR #9 (Leonardo Reyes, punto 3): un correo registrado y uno no
        // registrado deben producir la misma respuesta, el mismo código y el mismo
        // conteo de intentos; de lo contrario el bloqueo de D-07 permite enumerar
        // cuentas (un correo inexistente nunca acumulaba fallos ni se bloqueaba).
        java.util.Optional<User> maybeUser = userRepository.findByEmail(normalizedEmail);
        boolean passwordMatches = maybeUser.isPresent()
                && passwordEncoder.matches(request.password(), maybeUser.get().getPassword());

        // D-14: la contraseña se valida ANTES de revelar el estado de la cuenta, para
        // que un intento con contraseña incorrecta no confirme que la cuenta existe
        // ni que está suspendida/eliminada (ver CP-BE-09).
        if (!passwordMatches) {
            registerFailedAttempt(attemptKey);
            throw new UnauthorizedException("Credenciales incorrectas");
        }

        User user = maybeUser.get();

        if (user.getStatus() == UserStatus.BANNED) {
            throw new UnauthorizedException("Tu cuenta ha sido suspendida. Contacta a soporte.");
        }

        if (user.getStatus() == UserStatus.DELETED) {
            throw new UnauthorizedException("La cuenta asociada a este correo ha sido eliminada.");
        }

        loginAttempts.remove(attemptKey);

        user.setLastLoginAt(LocalDateTime.now());
        userRepository.save(user);

        String token = JwtTokenService.issue(user.getId(), user.getRole());

        return new LoginResponse(toDto(user), token);
    }

    // Revisión PR #9 (punto 3): la clave combina el correo normalizado con la IP
    // del cliente para que bloquear una cuenta requiera fallar repetidamente desde
    // la misma IP, y no se pueda bloquear la cuenta de otra persona a distancia.
    // Limitación conocida y documentada (ver README): la IP se toma tal como la
    // reporta la petición; detrás de un proxy sin cabeceras confiables, varios
    // clientes pueden compartir la misma IP observada.
    private static String buildAttemptKey(String normalizedEmail, String clientIp) {
        String ip = (clientIp == null || clientIp.isBlank()) ? DEFAULT_CLIENT_IP : clientIp.trim();
        return normalizedEmail + "|" + ip;
    }

    private void checkNotLocked(String attemptKey) {
        LoginAttemptState state = loginAttempts.get(attemptKey);
        if (state != null && state.lockedUntil != null && LocalDateTime.now().isBefore(state.lockedUntil)) {
            throw new UnauthorizedException(
                    "Demasiados intentos fallidos. Intenta nuevamente más tarde.");
        }
    }

    private void registerFailedAttempt(String attemptKey) {
        LocalDateTime now = LocalDateTime.now();
        long lockMinutes = resolveLockMinutes();
        LoginAttemptState state = loginAttempts.computeIfAbsent(attemptKey, k -> new LoginAttemptState());
        if (state.windowStart == null || state.windowStart.plusMinutes(lockMinutes).isBefore(now)) {
            state.windowStart = now;
            state.failureCount = 0;
        }
        state.failureCount++;
        if (state.failureCount >= resolveMaxFailedAttempts()) {
            state.lockedUntil = now.plusMinutes(lockMinutes);
        }
    }

    public List<UserDto> findAll() {
        Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
        boolean isAdmin = authentication != null && authentication.getAuthorities().stream()
                .anyMatch(authority -> authority.getAuthority().equals("ROLE_ADMIN"));
        String callerId = authentication != null ? authentication.getName() : null;

        // D-10: un no-administrador no ve el correo ni el último acceso de OTROS
        // usuarios. Sobre sus propios datos (callerId == user.getId()) conserva la
        // información completa, ya que el login y el perfil la necesitan.
        return userRepository.findAll().stream()
                .map(user -> {
                    boolean isSelf = callerId != null && callerId.equals(user.getId());
                    return (isAdmin || isSelf) ? toDto(user) : toMaskedDto(user);
                })
                .toList();
    }

    public UserDto updateRole(String userId, UpdateUserRoleRequest request) {
        User user = getUser(userId);
        user.setRole(request.role());
        markUpdated(user);
        return toDto(userRepository.save(user));
    }

    public UserDto applyAction(String userId, UserActionRequest request) {
        User user = getUser(userId);
        UserAction action;
        try {
            action = UserAction.valueOf(request.accion().toUpperCase(Locale.ROOT));
        } catch (IllegalArgumentException ex) {
            throw new BadRequestException("Acción de usuario no soportada: " + request.accion());
        }

        switch (action) {
            case BAN -> user.setStatus(UserStatus.BANNED);
            case UNBAN -> user.setStatus(UserStatus.ACTIVE);
            case DELETE -> user.setStatus(UserStatus.DELETED);
        }

        markUpdated(user);
        return toDto(userRepository.save(user));
    }

    // D-16: deja constancia de cuándo y quién (id del usuario autenticado) hizo el
    // último cambio de datos. Sin sesión, updatedBy queda null, como reviewedBy en
    // PostService.
    private void markUpdated(User user) {
        Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
        user.setUpdatedAt(LocalDateTime.now());
        user.setUpdatedBy(authentication != null ? authentication.getName() : null);
    }

    public UserDto getById(String userId) {
        return toDto(getUser(userId));
    }

    private User getUser(String userId) {
        return userRepository.findById(userId)
                .orElseThrow(() -> new ResourceNotFoundException("Usuario no encontrado"));
    }

    private UserDto toDto(User user) {
        return new UserDto(
                user.getId(),
                user.getName(),
                user.getEmail(),
                user.getRole(),
                user.getStatus(),
                user.getCreatedAt(),
                user.getLastLoginAt()
        );
    }

    private UserDto toMaskedDto(User user) {
        return new UserDto(
                user.getId(),
                user.getName(),
                null,
                user.getRole(),
                user.getStatus(),
                user.getCreatedAt(),
                null
        );
    }
}
