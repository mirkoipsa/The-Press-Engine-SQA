package com.software.TPE.model;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Suite de seguridad del Grupo 13 (SQA) para {@link User}.
 * Cubre el caso CP-BE-39 de casos/casos.csv.
 */
@DisplayName("User (modelo) - Seguridad (CP-BE-39)")
class UserTest {

    // Defecto PACS D-17: @Data genera un toString() con todos los campos, incluido el
    // hash de la contraseña, lo que puede filtrarse en logs si el objeto se imprime.
    @Test
    @DisplayName("CP-BE-39 La representación textual del usuario no debe contener el hash de la contraseña")
    @Tag("CP-BE-39")
    @Tag("defecto-conocido")
    void should_notIncludePassword_inToString() {
        String hash = "$2a$10$hashdeprueba";
        User user = User.builder()
                .id("1")
                .name("Ana")
                .email("ana@mail.com")
                .password(hash)
                .role(UserRole.READER)
                .status(UserStatus.ACTIVE)
                .build();

        assertThat(user.toString()).doesNotContain(hash);
    }
}
