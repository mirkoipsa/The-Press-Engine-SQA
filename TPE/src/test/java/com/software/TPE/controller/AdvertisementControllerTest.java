package com.software.TPE.controller;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.software.TPE.config.SecurityConfig;
import com.software.TPE.dto.AdvertisementUpdateRequest;
import com.software.TPE.model.AdvertisementStatus;
import com.software.TPE.service.AdvertisementService;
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
 * Suite de seguridad del Grupo 13 (SQA) para {@link AdvertisementController}.
 * Cubre el caso CP-BE-38 de casos/casos.csv.
 */
@WebMvcTest(AdvertisementController.class)
@Import(SecurityConfig.class)
@DisplayName("AdvertisementController - Seguridad (CP-BE-38)")
class AdvertisementControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @MockBean
    private AdvertisementService advertisementService;

    // Ver UserControllerTest para el motivo de este mock (EnableMongoAuditing en la
    // clase principal arrastrado por @WebMvcTest).
    @MockBean(name = "mongoMappingContext")
    private MongoMappingContext mongoMappingContext;

    @Autowired
    private ObjectMapper objectMapper;

    // Defecto PACS D-01: SecurityConfig autoriza anyRequest().permitAll(); un lector
    // puede aprobar/rechazar publicidades en lugar de recibir 403.
    @Test
    @DisplayName("CP-BE-38 Solo un administrador puede aprobar o rechazar publicidades")
    @Tag("CP-BE-38")
    @Tag("defecto-conocido")
    @WithMockUser(roles = "READER")
    void should_return403_when_nonAdminUpdatesAdStatus() throws Exception {
        AdvertisementUpdateRequest request = new AdvertisementUpdateRequest(AdvertisementStatus.APPROVED, null);

        mockMvc.perform(put("/api/advertisements/{adId}", "ad1")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(objectMapper.writeValueAsString(request)))
                .andExpect(status().isForbidden());

        verifyNoInteractions(advertisementService);
    }
}
