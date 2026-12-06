package com.software.TPE.controller;

import com.software.TPE.model.UserRole;
import com.software.TPE.security.JwtTokenService;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Prueba de integración HTTP real para NC-04.
 * Usa el servidor Servlet embebido (no MockMvc) y envía Content-Length fijo
 * para comprobar la respuesta del contenedor al exceder el límite multipart.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class UploadMultipartLimitIntegrationTest {

    private static final int MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024;
    private static final String BOUNDARY = "----TPE-NC04-Integration-Boundary";

    @LocalServerPort
    private int port;

    @Test
    @Tag("NC-04-INTEGRATION")
    void should_return413WithSafeMessage_whenUploadExceeds50MB() throws Exception {
        byte[] oversizedContent = new byte[MAX_FILE_SIZE_BYTES + 1];
        byte[] prefix = ("--" + BOUNDARY + "\r\n"
                + "Content-Disposition: form-data; name=\"image\"; filename=\"archivo-excedido.png\"\r\n"
                + "Content-Type: image/png\r\n\r\n").getBytes(StandardCharsets.UTF_8);
        byte[] suffix = ("\r\n--" + BOUNDARY + "--\r\n").getBytes(StandardCharsets.UTF_8);
        long contentLength = (long) prefix.length + oversizedContent.length + suffix.length;

        HttpURLConnection connection = (HttpURLConnection) new URL(
                "http://localhost:" + port + "/api/upload").openConnection();
        connection.setRequestMethod("POST");
        connection.setDoOutput(true);
        connection.setFixedLengthStreamingMode(contentLength);
        connection.setRequestProperty("Authorization", "Bearer "
                + JwtTokenService.issue("nc04-integration-user", UserRole.ADMIN));
        connection.setRequestProperty("Content-Type", "multipart/form-data; boundary=" + BOUNDARY);

        try {
            try (OutputStream output = connection.getOutputStream()) {
                output.write(prefix);
                output.write(oversizedContent);
                output.write(suffix);
            }

            int status = connection.getResponseCode();
            InputStream responseStream = status >= 400
                    ? connection.getErrorStream()
                    : connection.getInputStream();
            String responseBody;
            try (InputStream input = responseStream) {
                responseBody = new String(input.readAllBytes(), StandardCharsets.UTF_8);
            }

            assertThat(status).isEqualTo(413);
            assertThat(responseBody)
                    .contains("\"status\":413")
                    .contains("El archivo supera el tamaño máximo permitido (50 MB)")
                    .doesNotContain("MaxUploadSizeExceededException")
                    .doesNotContain("org.springframework")
                    .doesNotContain("archivo-excedido.png");
        } finally {
            connection.disconnect();
        }
    }
}
