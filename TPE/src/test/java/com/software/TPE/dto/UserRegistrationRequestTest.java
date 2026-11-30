package com.software.TPE.dto;

import jakarta.validation.ConstraintViolation;
import jakarta.validation.Validation;
import jakarta.validation.Validator;
import jakarta.validation.ValidatorFactory;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.Arguments;
import org.junit.jupiter.params.provider.MethodSource;
import org.junit.jupiter.params.provider.ValueSource;

import java.util.Set;
import java.util.stream.Stream;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Suite de seguridad del Grupo 13 (SQA) para las restricciones de Bean Validation de
 * {@link UserRegistrationRequest}. Cubre los casos CP-BE-19 y CP-BE-20 de casos/casos.csv.
 */
@DisplayName("UserRegistrationRequest - Seguridad (CP-BE-19, CP-BE-20)")
class UserRegistrationRequestTest {

    private static ValidatorFactory validatorFactory;
    private static Validator validator;

    @BeforeAll
    static void setUpValidator() {
        validatorFactory = Validation.buildDefaultValidatorFactory();
        validator = validatorFactory.getValidator();
    }

    @AfterAll
    static void closeValidator() {
        validatorFactory.close();
    }

    private UserRegistrationRequest requestWithPassword(String password) {
        return new UserRegistrationRequest("Ana", "ana@mail.com", password);
    }

    private boolean hasPasswordLengthViolation(UserRegistrationRequest request) {
        Set<ConstraintViolation<UserRegistrationRequest>> violations = validator.validate(request);
        return violations.stream().anyMatch(v -> v.getPropertyPath().toString().equals("password")
                && v.getMessage().equals("La contraseña debe tener al menos 8 caracteres"));
    }

    private static Stream<Arguments> passwordLengthBoundaryCases() {
        return Stream.of(
                Arguments.of("Abcde12", true),   // 7 caracteres: debe violar la restricción
                Arguments.of("Abcdef12", false)  // 8 caracteres: no debe violarla
        );
    }

    @ParameterizedTest(name = "[{index}] password=\"{0}\" -> violación esperada: {1}")
    @MethodSource("passwordLengthBoundaryCases")
    @DisplayName("CP-BE-19 Límite de longitud de contraseña (7 rechazada, 8 aceptada)")
    @Tag("CP-BE-19")
    void should_rejectPassword_when_shorterThan8(String password, boolean expectViolation) {
        assertThat(hasPasswordLengthViolation(requestWithPassword(password))).isEqualTo(expectViolation);
    }

    // Defecto PACS D-13: el DTO solo declara @Size(min = 8) sobre la contraseña; no exige
    // mayúsculas ni números, así que estas contraseñas de 8+ caracteres pasan la
    // validación sin ninguna violación hoy.
    @ParameterizedTest
    @ValueSource(strings = {"abcdefgh", "ABCDEFGH", "Abcdefgh"})
    @DisplayName("CP-BE-20 Una contraseña de 8+ caracteres sin mayúscula o sin número se rechaza por complejidad")
    @Tag("CP-BE-20")
    @Tag("defecto-conocido")
    void should_rejectPassword_when_missingUppercaseOrDigit(String password) {
        Set<ConstraintViolation<UserRegistrationRequest>> violations =
                validator.validate(requestWithPassword(password));

        assertThat(violations).anyMatch(v -> v.getPropertyPath().toString().equals("password"));
    }

    @ParameterizedTest
    @ValueSource(strings = {"ana", "@mail.com", "ana@", ""})
    @DisplayName("CP-BE-21 Correos mal formados se rechazan en el DTO")
    @Tag("CP-BE-21")
    void should_rejectMalformedEmail(String email) {
        UserRegistrationRequest request = new UserRegistrationRequest("Ana", email, "Abcdef12");

        Set<ConstraintViolation<UserRegistrationRequest>> violations = validator.validate(request);

        assertThat(violations).anyMatch(v -> v.getPropertyPath().toString().equals("email"));
    }

    // Defecto PACS D-13: el validador @Email de Hibernate Validator no exige un dominio
    // con TLD, así que 'ana@mail' (sin punto) pasa sin ninguna violación, tal como
    // anticipaba el caso ("caso de riesgo").
    @Test
    @DisplayName("CP-BE-21 Un correo sin TLD ('ana@mail') también debe rechazarse")
    @Tag("CP-BE-21")
    @Tag("defecto-conocido")
    void should_rejectMalformedEmail_whenMissingTld() {
        UserRegistrationRequest request = new UserRegistrationRequest("Ana", "ana@mail", "Abcdef12");

        Set<ConstraintViolation<UserRegistrationRequest>> violations = validator.validate(request);

        assertThat(violations).anyMatch(v -> v.getPropertyPath().toString().equals("email"));
    }
}
