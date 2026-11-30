package com.software.TPE.dto;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

import java.lang.reflect.RecordComponent;
import java.util.Arrays;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Suite de seguridad del Grupo 13 (SQA) para {@link UserDto}.
 * Cubre el caso CP-BE-12 de casos/casos.csv.
 */
@DisplayName("UserDto - Seguridad (CP-BE-12)")
class UserDtoTest {

    @Test
    @DisplayName("CP-BE-12 El DTO que sale hacia el cliente no incluye la contraseña/hash")
    @Tag("CP-BE-12")
    void should_notExposePassword_inUserDto() {
        RecordComponent[] components = UserDto.class.getRecordComponents();

        assertThat(Arrays.stream(components).map(RecordComponent::getName))
                .doesNotContain("password");
    }
}
