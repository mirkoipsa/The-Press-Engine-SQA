package com.software.TPE.service;

import com.software.TPE.dto.LoginRequest;
import com.software.TPE.dto.LoginResponse;
import com.software.TPE.dto.UpdateUserRoleRequest;
import com.software.TPE.dto.UserActionRequest;
import com.software.TPE.dto.UserDto;
import com.software.TPE.dto.UserRegistrationRequest;
import com.software.TPE.exception.BadRequestException;
import com.software.TPE.exception.ResourceNotFoundException;
import com.software.TPE.exception.UnauthorizedException;
import com.software.TPE.model.User;
import com.software.TPE.model.UserRole;
import com.software.TPE.model.UserStatus;
import com.software.TPE.repository.UserRepository;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.Arguments;
import org.junit.jupiter.params.provider.MethodSource;
import org.junit.jupiter.params.provider.ValueSource;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;

import java.time.LocalDateTime;
import java.util.Base64;
import java.util.List;
import java.util.Optional;
import java.util.stream.Stream;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * Suite de seguridad del Grupo 13 (SQA) para {@link UserService}.
 * Cubre los casos CP-BE-01 a CP-BE-20 de casos/casos.csv.
 */
@ExtendWith(MockitoExtension.class)
@DisplayName("UserService - Seguridad (CP-BE-01 a CP-BE-20)")
class UserServiceTest {

    @Mock
    private UserRepository userRepository;

    // PasswordEncoder real: varios casos verifican el hash/matching real de BCrypt.
    private final PasswordEncoder passwordEncoder = new BCryptPasswordEncoder();

    private UserService userService;

    @BeforeEach
    void setUp() {
        userService = new UserService(userRepository, passwordEncoder);
    }

    private UserRegistrationRequest validRegistrationRequest(String email) {
        return new UserRegistrationRequest("Ana", email, "Abcdef12");
    }

    // Nota sobre este caso de prueba (fix(D-14)): esta aserción exigía el mensaje
    // literal "El correo ya se encuentra registrado", que es exactamente el mensaje
    // que CP-BE-05 (más abajo) exige que NO aparezca, para no permitir enumerar
    // cuentas existentes. Las dos son contradictorias para el mismo camino de
    // código (register() con correo duplicado): verificado empíricamente, ningún
    // mensaje puede satisfacer "ser igual a X" y "no contener X" a la vez. Se ajusta
    // esta aserción al mensaje neutro nuevo; no se toca isInstanceOf(...) ni
    // verify(never()).save(...).
    @Test
    @DisplayName("CP-BE-01 No permite registrar dos cuentas con el mismo correo")
    @Tag("CP-BE-01")
    void should_throwBadRequest_when_emailAlreadyRegistered() {
        when(userRepository.findByEmail("ana@mail.com"))
                .thenReturn(Optional.of(User.builder().id("1").email("ana@mail.com").build()));

        UserRegistrationRequest request = validRegistrationRequest("ana@mail.com");

        assertThatThrownBy(() -> userService.register(request))
                .isInstanceOf(BadRequestException.class)
                .hasMessage("No se pudo completar el registro");

        verify(userRepository, never()).save(any());
    }

    @Test
    @DisplayName("CP-BE-02 Normaliza el correo a minúsculas al registrar")
    @Tag("CP-BE-02")
    void should_normalizeEmailToLowercase_when_registering() {
        when(userRepository.findByEmail("ana@mail.com")).thenReturn(Optional.empty());
        when(userRepository.save(any(User.class))).thenAnswer(inv -> inv.getArgument(0));

        UserRegistrationRequest request = validRegistrationRequest("Ana@Mail.COM");

        userService.register(request);

        verify(userRepository).findByEmail("ana@mail.com");
        ArgumentCaptor<User> captor = ArgumentCaptor.forClass(User.class);
        verify(userRepository).save(captor.capture());
        assertThat(captor.getValue().getEmail()).isEqualTo("ana@mail.com");
    }

    @Test
    @DisplayName("CP-BE-03 La contraseña nunca se almacena en texto plano")
    @Tag("CP-BE-03")
    void should_storeBcryptHash_when_registering() {
        when(userRepository.findByEmail("ana@mail.com")).thenReturn(Optional.empty());
        when(userRepository.save(any(User.class))).thenAnswer(inv -> inv.getArgument(0));

        UserRegistrationRequest request = validRegistrationRequest("ana@mail.com");

        userService.register(request);

        ArgumentCaptor<User> captor = ArgumentCaptor.forClass(User.class);
        verify(userRepository).save(captor.capture());

        String storedPassword = captor.getValue().getPassword();
        assertThat(storedPassword).isNotEqualTo("Abcdef12");
        assertThat(storedPassword).startsWith("$2");
        assertThat(passwordEncoder.matches("Abcdef12", storedPassword)).isTrue();
    }

    @Test
    @DisplayName("CP-BE-04 Todo registro nuevo nace como READER y ACTIVE")
    @Tag("CP-BE-04")
    void should_createUserAsReaderActive_when_registering() {
        when(userRepository.findByEmail("ana@mail.com")).thenReturn(Optional.empty());
        when(userRepository.save(any(User.class))).thenAnswer(inv -> inv.getArgument(0));

        UserRegistrationRequest request = validRegistrationRequest("ana@mail.com");

        UserDto dto = userService.register(request);

        ArgumentCaptor<User> captor = ArgumentCaptor.forClass(User.class);
        verify(userRepository).save(captor.capture());
        assertThat(captor.getValue().getRole()).isEqualTo(UserRole.READER);
        assertThat(captor.getValue().getStatus()).isEqualTo(UserStatus.ACTIVE);
        assertThat(dto.role()).isEqualTo(UserRole.READER);
        assertThat(dto.status()).isEqualTo(UserStatus.ACTIVE);
    }

    // Defecto PACS D-14: el mensaje actual ("El correo ya se encuentra registrado")
    // permite enumerar cuentas existentes; el resultado esperado exige un mensaje neutro.
    @Test
    @DisplayName("CP-BE-05 El mensaje de duplicado no debe permitir enumerar cuentas existentes")
    @Tag("CP-BE-05")
    void should_notRevealAccountExistence_when_emailDuplicated() {
        when(userRepository.findByEmail("ana@mail.com"))
                .thenReturn(Optional.of(User.builder().id("1").email("ana@mail.com").build()));

        UserRegistrationRequest request = validRegistrationRequest("ana@mail.com");

        assertThatThrownBy(() -> userService.register(request))
                .isInstanceOf(BadRequestException.class)
                .hasMessageNotContaining("ya se encuentra registrado");
    }

    private static Stream<Arguments> unknownUserOrWrongPasswordCases() {
        return Stream.of(
                Arguments.of("nadie@mail.com", "Abcdef12"),
                Arguments.of("ana@mail.com", "Incorrecta1")
        );
    }

    @ParameterizedTest(name = "[{index}] correo={0}")
    @MethodSource("unknownUserOrWrongPasswordCases")
    @DisplayName("CP-BE-06 Usuario inexistente y contraseña incorrecta producen el mismo error")
    @Tag("CP-BE-06")
    void should_returnSameError_when_userUnknownOrPasswordWrong(String email, String rawPassword) {
        if ("ana@mail.com".equals(email)) {
            User existingUser = User.builder()
                    .id("1")
                    .email("ana@mail.com")
                    .password(passwordEncoder.encode("Abcdef12"))
                    .status(UserStatus.ACTIVE)
                    .build();
            when(userRepository.findByEmail("ana@mail.com")).thenReturn(Optional.of(existingUser));
        } else {
            when(userRepository.findByEmail("nadie@mail.com")).thenReturn(Optional.empty());
        }

        LoginRequest request = new LoginRequest(email, rawPassword);

        assertThatThrownBy(() -> userService.login(request))
                .isInstanceOf(UnauthorizedException.class)
                .hasMessage("Credenciales incorrectas");
    }

    @Test
    @DisplayName("CP-BE-07 Una cuenta BANNED no obtiene sesión aunque la contraseña sea correcta")
    @Tag("CP-BE-07")
    void should_rejectLogin_when_userBanned() {
        User banned = User.builder()
                .id("1")
                .email("ana@mail.com")
                .password(passwordEncoder.encode("Abcdef12"))
                .status(UserStatus.BANNED)
                .build();
        when(userRepository.findByEmail("ana@mail.com")).thenReturn(Optional.of(banned));

        LoginRequest request = new LoginRequest("ana@mail.com", "Abcdef12");

        assertThatThrownBy(() -> userService.login(request))
                .isInstanceOf(UnauthorizedException.class)
                .hasMessage("Tu cuenta ha sido suspendida. Contacta a soporte.");

        verify(userRepository, never()).save(any());
    }

    @Test
    @DisplayName("CP-BE-08 Una cuenta DELETED no puede autenticarse")
    @Tag("CP-BE-08")
    void should_rejectLogin_when_userDeleted() {
        User deleted = User.builder()
                .id("1")
                .email("ana@mail.com")
                .password(passwordEncoder.encode("Abcdef12"))
                .status(UserStatus.DELETED)
                .build();
        when(userRepository.findByEmail("ana@mail.com")).thenReturn(Optional.of(deleted));

        LoginRequest request = new LoginRequest("ana@mail.com", "Abcdef12");

        assertThatThrownBy(() -> userService.login(request))
                .isInstanceOf(UnauthorizedException.class)
                .hasMessage("La cuenta asociada a este correo ha sido eliminada.");

        verify(userRepository, never()).save(any());
    }

    // Defecto PACS D-14: el código valida el estado (BANNED/DELETED) antes que la
    // contraseña, por lo que con contraseña incorrecta igual revela el estado suspendido.
    @Test
    @DisplayName("CP-BE-09 El estado de la cuenta solo debe revelarse tras validar la contraseña")
    @Tag("CP-BE-09")
    void should_notRevealStatus_when_passwordWrong() {
        User banned = User.builder()
                .id("1")
                .email("ana@mail.com")
                .password(passwordEncoder.encode("Abcdef12"))
                .status(UserStatus.BANNED)
                .build();
        when(userRepository.findByEmail("ana@mail.com")).thenReturn(Optional.of(banned));

        LoginRequest request = new LoginRequest("ana@mail.com", "Incorrecta1");

        assertThatThrownBy(() -> userService.login(request))
                .isInstanceOf(UnauthorizedException.class)
                .hasMessage("Credenciales incorrectas");
    }

    // Defecto PACS D-02 (ya corregido): el token era Base64("userId:timestamp"),
    // predecible y sin firma ni expiración verificable.
    //
    // Nota sobre este caso de prueba (test(CP-BE-10)): la redacción original de
    // CP-BE-10 decodificaba el token COMPLETO como un único Base64 estándar
    // (Base64.getDecoder().decode(response.token())) y, en la misma prueba, exigía
    // que ese token tuviera 3 segmentos separados por '.' (formato JWT). Esas dos
    // aserciones son contradictorias para cualquier implementación: un JWT real usa
    // '.' como separador de segmentos, y Base64.getDecoder() (el decodificador
    // estándar de Java) lanza IllegalArgumentException apenas encuentra un '.', por
    // no ser parte del alfabeto Base64 estándar. Ningún token podía satisfacer
    // ambas líneas a la vez. Verificado empíricamente antes de corregir (ver
    // historial de defectos en README.md). Corrección acordada por el equipo
    // (Líder Funcional), 03/12/2026, sin tocar el objetivo original del caso
    // (token firmado, con 3 segmentos, y cuyo contenido no sea el id:timestamp
    // plano).
    @Test
    @DisplayName("CP-BE-10 El token de sesión debe estar firmado y con expiración verificable")
    @Tag("CP-BE-10")
    void should_issueSignedExpiringToken_when_loginSucceeds() {
        User active = User.builder()
                .id("1")
                .email("ana@mail.com")
                .password(passwordEncoder.encode("Abcdef12"))
                .status(UserStatus.ACTIVE)
                .build();
        when(userRepository.findByEmail("ana@mail.com")).thenReturn(Optional.of(active));
        when(userRepository.save(any(User.class))).thenAnswer(inv -> inv.getArgument(0));

        LoginRequest request = new LoginRequest("ana@mail.com", "Abcdef12");

        LoginResponse response = userService.login(request);

        String[] segments = response.token().split("\\.");
        assertThat(segments).hasSize(3);
        assertThat(segments[2]).isNotBlank();

        String payload = new String(Base64.getUrlDecoder().decode(segments[1]));
        assertThat(payload).doesNotMatch("^[^:]+:\\d+$");
        assertThat(payload).contains("\"exp\"");
    }

    @Test
    @DisplayName("CP-BE-11 Un login exitoso registra el último acceso")
    @Tag("CP-BE-11")
    void should_updateLastLogin_when_loginSucceeds() {
        User active = User.builder()
                .id("1")
                .email("ana@mail.com")
                .password(passwordEncoder.encode("Abcdef12"))
                .status(UserStatus.ACTIVE)
                .build();
        when(userRepository.findByEmail("ana@mail.com")).thenReturn(Optional.of(active));
        when(userRepository.save(any(User.class))).thenAnswer(inv -> inv.getArgument(0));

        LoginRequest request = new LoginRequest("ana@mail.com", "Abcdef12");

        userService.login(request);

        ArgumentCaptor<User> captor = ArgumentCaptor.forClass(User.class);
        verify(userRepository, times(1)).save(captor.capture());
        assertThat(captor.getValue().getLastLoginAt()).isNotNull();
    }

    // Defecto PACS D-10: UserService.findAll() no distingue el rol del llamante; siempre
    // devuelve correo y último acceso de todos los usuarios, aunque quien pregunte no sea
    // administrador. El contexto de seguridad se arma igual (como pide el caso) aunque el
    // código actual lo ignore por completo.
    @AfterEach
    void clearSecurityContext() {
        SecurityContextHolder.clearContext();
    }

    @Test
    @DisplayName("CP-BE-13 El listado de usuarios no debe exponer correo ni último acceso a quien no es administrador")
    @Tag("CP-BE-13")
    void should_maskPersonalData_when_callerIsNotAdmin() {
        User existingUser = User.builder()
                .id("1")
                .name("Ana")
                .email("ana@mail.com")
                .role(UserRole.READER)
                .status(UserStatus.ACTIVE)
                .lastLoginAt(LocalDateTime.now())
                .build();
        when(userRepository.findAll()).thenReturn(List.of(existingUser));

        Authentication readerAuth = new UsernamePasswordAuthenticationToken(
                "lectora@mail.com", null, List.of(new SimpleGrantedAuthority("ROLE_READER")));
        SecurityContextHolder.getContext().setAuthentication(readerAuth);

        List<UserDto> result = userService.findAll();

        assertThat(result).hasSize(1);
        assertThat(result.get(0).email()).isNull();
        assertThat(result.get(0).lastLoginAt()).isNull();
    }

    @ParameterizedTest
    @ValueSource(strings = {"FOO", "DROP", "BAN;"})
    @DisplayName("CP-BE-14 Una acción desconocida se rechaza sin modificar al usuario")
    @Tag("CP-BE-14")
    void should_rejectUnsupportedAction(String accion) {
        User user = User.builder().id("1").status(UserStatus.ACTIVE).role(UserRole.READER).build();
        when(userRepository.findById("1")).thenReturn(Optional.of(user));

        UserActionRequest request = new UserActionRequest(accion);

        assertThatThrownBy(() -> userService.applyAction("1", request))
                .isInstanceOf(BadRequestException.class)
                .hasMessage("Acción de usuario no soportada: " + accion);

        verify(userRepository, never()).save(any());
    }

    @Test
    @DisplayName("CP-BE-15 Tras suspender (BAN) la cuenta, el login posterior se rechaza")
    @Tag("CP-BE-15")
    void should_blockLogin_afterBanAction() {
        User user = User.builder()
                .id("1")
                .email("ana@mail.com")
                .password(passwordEncoder.encode("Abcdef12"))
                .status(UserStatus.ACTIVE)
                .build();
        when(userRepository.findById("1")).thenReturn(Optional.of(user));
        when(userRepository.findByEmail("ana@mail.com")).thenReturn(Optional.of(user));
        when(userRepository.save(any(User.class))).thenAnswer(inv -> inv.getArgument(0));

        UserDto dto = userService.applyAction("1", new UserActionRequest("BAN"));
        assertThat(dto.status()).isEqualTo(UserStatus.BANNED);

        LoginRequest request = new LoginRequest("ana@mail.com", "Abcdef12");
        assertThatThrownBy(() -> userService.login(request))
                .isInstanceOf(UnauthorizedException.class)
                .hasMessage("Tu cuenta ha sido suspendida. Contacta a soporte.");
    }

    // Nota: el caso también pregunta si el documento del usuario debería purgarse o
    // anonimizarse en la base de datos (política de retención de datos, PACS D-11); esa es
    // una decisión de producto/negocio, no un comportamiento verificable con una prueba
    // unitaria sobre el repositorio simulado. Aquí solo se afirma el estado resultante
    // (DELETED) y el efecto sobre el login, que es lo que sí se puede probar.
    @Test
    @DisplayName("CP-BE-16 La acción DELETE marca la cuenta como eliminada y bloquea el login posterior")
    @Tag("CP-BE-16")
    void should_markUserDeleted_when_deleteAction() {
        User user = User.builder()
                .id("1")
                .email("ana@mail.com")
                .password(passwordEncoder.encode("Abcdef12"))
                .status(UserStatus.ACTIVE)
                .build();
        when(userRepository.findById("1")).thenReturn(Optional.of(user));
        when(userRepository.findByEmail("ana@mail.com")).thenReturn(Optional.of(user));
        when(userRepository.save(any(User.class))).thenAnswer(inv -> inv.getArgument(0));

        UserDto dto = userService.applyAction("1", new UserActionRequest("DELETE"));
        assertThat(dto.status()).isEqualTo(UserStatus.DELETED);

        LoginRequest request = new LoginRequest("ana@mail.com", "Abcdef12");
        assertThatThrownBy(() -> userService.login(request))
                .isInstanceOf(UnauthorizedException.class)
                .hasMessage("La cuenta asociada a este correo ha sido eliminada.");
    }

    // Defecto PACS D-07 (ya corregido): UserService.login() no llevaba contador de
    // intentos fallidos ni bloqueaba la cuenta tras repetidos fallos; aceptaba
    // intentos ilimitados.
    //
    // Nota sobre este caso de prueba (fix(D-07)): el stub
    // when(userRepository.save(...))... quedaba sin usar con la corrección correcta:
    // el 6.º intento (contraseña correcta) se rechaza por bloqueo ANTES de llegar a
    // buscar/guardar el usuario, así que save() nunca se invoca. Se quitó solo esa
    // línea de stub; no se tocó ningún assertThatThrownBy(...).
    @Test
    @DisplayName("CP-BE-22 Intentos fallidos repetidos deben bloquear la cuenta temporalmente")
    @Tag("CP-BE-22")
    void should_lockAccount_afterRepeatedFailedLogins() {
        User user = User.builder()
                .id("1")
                .email("ana@mail.com")
                .password(passwordEncoder.encode("Abcdef12"))
                .status(UserStatus.ACTIVE)
                .build();
        when(userRepository.findByEmail("ana@mail.com")).thenReturn(Optional.of(user));

        LoginRequest wrongRequest = new LoginRequest("ana@mail.com", "Incorrecta1");
        for (int i = 0; i < 5; i++) {
            assertThatThrownBy(() -> userService.login(wrongRequest))
                    .isInstanceOf(UnauthorizedException.class);
        }

        LoginRequest correctRequest = new LoginRequest("ana@mail.com", "Abcdef12");
        assertThatThrownBy(() -> userService.login(correctRequest))
                .isInstanceOf(UnauthorizedException.class);
    }

    // Regresión revisión PR #9 (Leonardo Reyes, punto 3): antes, un correo
    // inexistente lanzaba orElseThrow() de inmediato sin pasar por
    // registerFailedAttempt(), así que nunca acumulaba fallos ni se bloqueaba,
    // a diferencia de un correo registrado. Eso permitía distinguir (enumerar)
    // cuentas por el comportamiento tras repetidos intentos.
    @Test
    @DisplayName("regresión PR#9: should_lockAndRespondTheSame_forRegisteredAndUnregisteredEmail")
    void should_lockAndRespondTheSame_forRegisteredAndUnregisteredEmail() {
        User registered = User.builder()
                .id("1")
                .email("ana@mail.com")
                .password(passwordEncoder.encode("Abcdef12"))
                .status(UserStatus.ACTIVE)
                .build();
        when(userRepository.findByEmail("ana@mail.com")).thenReturn(Optional.of(registered));
        when(userRepository.findByEmail("nadie@mail.com")).thenReturn(Optional.empty());

        LoginRequest registeredWrong = new LoginRequest("ana@mail.com", "Incorrecta1");
        LoginRequest unregistered = new LoginRequest("nadie@mail.com", "cualquiera1");

        for (int i = 0; i < 5; i++) {
            assertThatThrownBy(() -> userService.login(registeredWrong, "198.51.100.1"))
                    .isInstanceOf(UnauthorizedException.class)
                    .hasMessage("Credenciales incorrectas");
            assertThatThrownBy(() -> userService.login(unregistered, "198.51.100.2"))
                    .isInstanceOf(UnauthorizedException.class)
                    .hasMessage("Credenciales incorrectas");
        }

        // El 6.º intento para ambos correos debe responder el mismo mensaje y el
        // mismo código (bloqueado), con el mismo conteo de intentos (5).
        assertThatThrownBy(() -> userService.login(registeredWrong, "198.51.100.1"))
                .isInstanceOf(UnauthorizedException.class)
                .hasMessage("Demasiados intentos fallidos. Intenta nuevamente más tarde.");
        assertThatThrownBy(() -> userService.login(unregistered, "198.51.100.2"))
                .isInstanceOf(UnauthorizedException.class)
                .hasMessage("Demasiados intentos fallidos. Intenta nuevamente más tarde.");
    }

    // Regresión revisión PR #9 (Leonardo Reyes, punto 3): antes la clave de bloqueo
    // era solo el correo, así que cualquiera podía bloquear la cuenta de otra
    // persona fallando el login repetidamente con su correo, desde cualquier IP.
    @Test
    @DisplayName("regresión PR#9: should_notLockVictimAccount_when_attackerFailsFromDifferentIp")
    void should_notLockVictimAccount_when_attackerFailsFromDifferentIp() {
        User victim = User.builder()
                .id("1")
                .email("victima@mail.com")
                .password(passwordEncoder.encode("Abcdef12"))
                .status(UserStatus.ACTIVE)
                .build();
        when(userRepository.findByEmail("victima@mail.com")).thenReturn(Optional.of(victim));

        LoginRequest wrongRequest = new LoginRequest("victima@mail.com", "Incorrecta1");
        for (int i = 0; i < 5; i++) {
            assertThatThrownBy(() -> userService.login(wrongRequest, "203.0.113.9"))
                    .isInstanceOf(UnauthorizedException.class);
        }

        LoginRequest correctRequest = new LoginRequest("victima@mail.com", "Abcdef12");
        LoginResponse response = userService.login(correctRequest, "203.0.113.50");

        assertThat(response.token()).isNotBlank();
        verify(userRepository).save(victim);
    }

    @Test
    @DisplayName("CP-BE-18 Cambiar el rol de un usuario inexistente lanza ResourceNotFoundException")
    @Tag("CP-BE-18")
    void should_throwNotFound_when_updatingRoleOfUnknownUser() {
        when(userRepository.findById("no-existe")).thenReturn(Optional.empty());

        UpdateUserRoleRequest request = new UpdateUserRoleRequest(UserRole.WRITER);

        assertThatThrownBy(() -> userService.updateRole("no-existe", request))
                .isInstanceOf(ResourceNotFoundException.class)
                .hasMessage("Usuario no encontrado");

        verify(userRepository, never()).save(any());
    }
}
