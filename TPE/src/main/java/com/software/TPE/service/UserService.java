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
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class UserService {

    private final UserRepository userRepository;
    private final PasswordEncoder passwordEncoder;

    public UserDto register(UserRegistrationRequest request) {
        String normalizedEmail = request.email().toLowerCase(Locale.ROOT);
        // D-14: mensaje neutro; no confirma si el correo ya existe (evita enumeración
        // de cuentas).
        userRepository.findByEmail(normalizedEmail).ifPresent(user -> {
            throw new BadRequestException("No se pudo completar el registro");
        });

        User user = User.builder()
                .id(UUID.randomUUID().toString())
                .name(request.name())
                .email(normalizedEmail)
                .password(passwordEncoder.encode(request.password()))
                .role(UserRole.READER)
                .status(UserStatus.ACTIVE)
                .createdAt(LocalDateTime.now())
                .build();

        User saved = userRepository.save(user);
        return toDto(saved);
    }

    public LoginResponse login(LoginRequest request) {
        User user = userRepository.findByEmail(request.email().toLowerCase(Locale.ROOT))
                .orElseThrow(() -> new UnauthorizedException("Credenciales incorrectas"));

        // D-14: la contraseña se valida ANTES de revelar el estado de la cuenta, para
        // que un intento con contraseña incorrecta no confirme que la cuenta existe
        // ni que está suspendida/eliminada (ver CP-BE-09).
        if (!passwordEncoder.matches(request.password(), user.getPassword())) {
            throw new UnauthorizedException("Credenciales incorrectas");
        }

        if (user.getStatus() == UserStatus.BANNED) {
            throw new UnauthorizedException("Tu cuenta ha sido suspendida. Contacta a soporte.");
        }

        if (user.getStatus() == UserStatus.DELETED) {
            throw new UnauthorizedException("La cuenta asociada a este correo ha sido eliminada.");
        }

        user.setLastLoginAt(LocalDateTime.now());
        userRepository.save(user);

        String token = JwtTokenService.issue(user.getId(), user.getRole());

        return new LoginResponse(toDto(user), token);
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

        return toDto(userRepository.save(user));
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
