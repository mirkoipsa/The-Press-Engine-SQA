package com.software.TPE.controller;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.software.TPE.config.SecurityConfig;
import com.software.TPE.dto.WriterApplicationUpdateRequest;
import com.software.TPE.model.WriterApplicationStatus;
import com.software.TPE.service.WriterApplicationService;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.context.annotation.Import;
import org.springframework.data.mongodb.core.mapping.MongoMappingContext;
import org.springframework.http.MediaType;
import org.springframework.security.test.context.support.WithMockUser;
import org.springframework.test.web.servlet.MockMvc;

import static org.mockito.Mockito.verifyNoInteractions;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * Suite de seguridad del Grupo 13 (SQA) para {@link WriterApplicationController}.
 * Cubre el caso CP-BE-44 de casos/casos.csv.
 */
@WebMvcTest(WriterApplicationController.class)
@Import(SecurityConfig.class)
@DisplayName("WriterApplicationController - Seguridad (CP-BE-44)")
class WriterApplicationControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @MockBean
    private WriterApplicationService writerApplicationService;

    // Ver UserControllerTest para el motivo de este mock (EnableMongoAuditing en la
    // clase principal arrastrado por @WebMvcTest).
    @MockBean(name = "mongoMappingContext")
    private MongoMappingContext mongoMappingContext;

    @Autowired
    private ObjectMapper objectMapper;

    // Defecto PACS D-01: SecurityConfig autoriza anyRequest().permitAll(); un lector
    // puede aprobar su propia solicitud de escritor en lugar de recibir 403.
    @Test
    @DisplayName("CP-BE-44 Un usuario no puede aprobar su propia solicitud de escritor")
    @Tag("CP-BE-44")
    @Tag("defecto-conocido")
    @WithMockUser(roles = "READER")
    void should_return403_when_nonAdminApprovesApplication() throws Exception {
        WriterApplicationUpdateRequest request = new WriterApplicationUpdateRequest(WriterApplicationStatus.APROBADA);

        mockMvc.perform(put("/api/solicitudes/{solicitudId}", "s1")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(objectMapper.writeValueAsString(request)))
                .andExpect(status().isForbidden());

        verifyNoInteractions(writerApplicationService);
    }
}
