package com.software.TPE.controller;

import com.software.TPE.config.SecurityConfig;
import com.software.TPE.service.FileStorageService;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.context.annotation.Import;
import org.springframework.data.mongodb.core.mapping.MongoMappingContext;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.web.servlet.MockMvc;

import static org.mockito.Mockito.verifyNoInteractions;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * Suite de seguridad del Grupo 13 (SQA) para {@link UploadController}.
 * Cubre el caso CP-BE-35 de casos/casos.csv.
 */
@WebMvcTest(UploadController.class)
@Import(SecurityConfig.class)
@DisplayName("UploadController - Seguridad (CP-BE-35)")
class UploadControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @MockBean
    private FileStorageService fileStorageService;

    // Ver UserControllerTest para el motivo de este mock (EnableMongoAuditing en la
    // clase principal arrastrado por @WebMvcTest).
    @MockBean(name = "mongoMappingContext")
    private MongoMappingContext mongoMappingContext;

    // Defecto PACS D-04: SecurityConfig declara POST /api/upload como permitAll
    // (línea 28); subir archivos no exige autenticación.
    @Test
    @DisplayName("CP-BE-35 Subir archivos exige autenticación")
    @Tag("CP-BE-35")
    @Tag("defecto-conocido")
    void should_return401_when_uploadWithoutAuthentication() throws Exception {
        MockMultipartFile file = new MockMultipartFile("image", "foto.png", "image/png", "datos".getBytes());

        mockMvc.perform(multipart("/api/upload").file(file))
                .andExpect(status().isUnauthorized());

        verifyNoInteractions(fileStorageService);
    }
}
