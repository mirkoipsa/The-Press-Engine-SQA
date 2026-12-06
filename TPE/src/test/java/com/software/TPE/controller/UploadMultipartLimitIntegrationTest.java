package com.software.TPE.controller;

import com.software.TPE.model.UserRole;
import com.software.TPE.security.JwtTokenService;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.client.TestRestTemplate;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Prueba de integración HTTP real para NC-04.
 * Usa el servidor Servlet embebido (no MockMvc) para ejercer el límite multipart
 * configurado en application.properties.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class UploadMultipartLimitIntegrationTest {

    private static final int MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024;

    @Autowired
    private TestRestTemplate restTemplate;

    @Test
    @Tag("NC-04-INTEGRATION")
    void should_return413WithSafeMessage_whenUploadExceeds50MB() {
        byte[] oversizedContent = new byte[MAX_FILE_SIZE_BYTES + 1];
        ByteArrayResource resource = new ByteArrayResource(oversizedContent) {
            @Override
            public String getFilename() {
                return "archivo-excedido.png";
            }
        };

        HttpHeaders partHeaders = new HttpHeaders();
        partHeaders.setContentType(MediaType.IMAGE_PNG);
        HttpEntity<ByteArrayResource> filePart = new HttpEntity<>(resource, partHeaders);

        MultiValueMap<String, Object> multipartBody = new LinkedMultiValueMap<>();
        multipartBody.add("image", filePart);

        HttpHeaders requestHeaders = new HttpHeaders();
        requestHeaders.setBearerAuth(JwtTokenService.issue("nc04-integration-user", UserRole.ADMIN));
        requestHeaders.setContentType(MediaType.MULTIPART_FORM_DATA);

        ResponseEntity<String> response = restTemplate.exchange(
                "/api/upload",
                HttpMethod.POST,
                new HttpEntity<>(multipartBody, requestHeaders),
                String.class
        );

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.PAYLOAD_TOO_LARGE);
        assertThat(response.getBody())
                .contains("\"status\":413")
                .contains("El archivo supera el tamaño máximo permitido (50 MB)")
                .doesNotContain("MaxUploadSizeExceededException")
                .doesNotContain("org.springframework")
                .doesNotContain("archivo-excedido.png");
    }
}
