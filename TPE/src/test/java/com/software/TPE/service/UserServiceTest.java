package com.software.TPE.service;

import com.software.TPE.dto.LoginRequest;
import com.software.TPE.dto.LoginResponse;
import com.software.TPE.dto.UserDto;
import com.software.TPE.dto.UserRegistrationRequest;
import com.software.TPE.exception.BadRequestException;
import com.software.TPE.exception.UnauthorizedException;
import com.software.TPE.model.User;
import com.software.TPE.model.UserRole;
import com.software.TPE.model.UserStatus;
import com.software.TPE.repository.UserRepository;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.Arguments;
import org.junit.jupiter.params.provider.MethodSource;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;

import java.util.Base64;
import java.util.Optional;
import java.util.stream.Stream;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * Suite de seguridad del Grupo 13 (SQA) para {@link UserService}.
 * Cubre los casos CP-BE-01 a CP-BE-10 de casos/casos.csv.
 */
@ExtendWith(MockitoExtension.class)
@DisplayName("UserService - Seguridad (CP-BE-01 a CP-BE-10)")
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

    @Test
    @DisplayName("CP-BE-01 No permite registrar dos cuentas con el mismo correo")
    @Tag("CP-BE-01")
    void should_throwBadRequest_when_emailAlreadyRegistered() {
        when(userRepository.findByEmail("ana@mail.com"))
                .thenReturn(Optional.of(User.builder().id("1").email("ana@mail.com").build()));

        UserRegistrationRequest request = validRegistrationRequest("ana@mail.com");

        assertThatThrownBy(() -> userService.register(request))
                .isInstanceOf(BadRequestException.class)
                .hasMessage("El correo ya se encuentra registrado");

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
    @Tag("defecto-conocido")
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
    @Tag("defecto-conocido")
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

    // Defecto PACS D-02: el token actual es Base64("userId:timestamp"), predecible y sin
    // firma ni expiración verificable.
    @Test
    @DisplayName("CP-BE-10 El token de sesión debe estar firmado y con expiración verificable")
    @Tag("CP-BE-10")
    @Tag("defecto-conocido")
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

        String decoded = new String(Base64.getDecoder().decode(response.token()));
        assertThat(decoded).doesNotMatch("^[^:]+:\\d+$");
        assertThat(response.token().split("\\.")).hasSize(3);
    }
}
