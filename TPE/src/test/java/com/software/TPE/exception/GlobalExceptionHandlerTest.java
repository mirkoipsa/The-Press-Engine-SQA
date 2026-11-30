package com.software.TPE.exception;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.http.ResponseEntity;

import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Suite de seguridad del Grupo 13 (SQA) para {@link GlobalExceptionHandler}.
 * Cubre el caso CP-BE-50 de casos/casos.csv.
 */
@DisplayName("GlobalExceptionHandler - Seguridad (CP-BE-50)")
class GlobalExceptionHandlerTest {

    private final GlobalExceptionHandler handler = new GlobalExceptionHandler();

    // Defecto PACS D-06: handleGeneric() devuelve ex.getMessage() tal cual, filtrando
    // detalles técnicos internos (p. ej. la cadena de conexión a MongoDB) al cliente.
    @Test
    @DisplayName("CP-BE-50 Un error interno no debe exponer detalles técnicos al cliente")
    @Tag("CP-BE-50")
    @Tag("defecto-conocido")
    void should_returnGenericMessage_when_unexpectedException() {
        RuntimeException ex = new RuntimeException("Connection refused: mongodb://localhost:27017");

        ResponseEntity<Map<String, Object>> response = handler.handleGeneric(ex);

        assertThat(response.getStatusCode().value()).isEqualTo(500);
        assertThat(response.getBody().toString()).doesNotContain("mongodb");
    }
}
