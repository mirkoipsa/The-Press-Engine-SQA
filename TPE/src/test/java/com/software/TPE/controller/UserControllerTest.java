package com.software.TPE.controller;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.software.TPE.config.SecurityConfig;
import com.software.TPE.dto.UpdateUserRoleRequest;
import com.software.TPE.model.UserRole;
import com.software.TPE.service.UserService;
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
 * Suite de seguridad del Grupo 13 (SQA) para {@link UserController}.
 * Cubre el caso CP-BE-17 de casos/casos.csv.
 */
@WebMvcTest(UserController.class)
@Import(SecurityConfig.class)
@DisplayName("UserController - Seguridad (CP-BE-17)")
class UserControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @MockBean
    private UserService userService;

    // ThePressEngineApplication tiene @EnableMongoAuditing a nivel de clase; @WebMvcTest
    // la usa como fuente de configuración y arrastra el MongoAuditingHandler aunque la
    // porción de datos de Mongo no se cargue en este slice. Se mockea su única
    // dependencia para que el contexto levante sin necesitar un MongoMappingContext real.
    @MockBean(name = "mongoMappingContext")
    private MongoMappingContext mongoMappingContext;

    @Autowired
    private ObjectMapper objectMapper;

    // Defecto PACS D-01: SecurityConfig autoriza anyRequest().permitAll() sin distinguir
    // roles, así que un lector autenticado puede invocar este endpoint de administración
    // y obtiene 200 en lugar de 403.
    @Test
    @DisplayName("CP-BE-17 Un lector no puede elevarse a administrador cambiando el rol de otro usuario")
    @Tag("CP-BE-17")
    @Tag("defecto-conocido")
    @WithMockUser(roles = "READER")
    void should_return403_when_nonAdminChangesRole() throws Exception {
        UpdateUserRoleRequest request = new UpdateUserRoleRequest(UserRole.ADMIN);

        mockMvc.perform(put("/api/users/{userId}/role", "u1")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(objectMapper.writeValueAsString(request)))
                .andExpect(status().isForbidden());

        verifyNoInteractions(userService);
    }
}
