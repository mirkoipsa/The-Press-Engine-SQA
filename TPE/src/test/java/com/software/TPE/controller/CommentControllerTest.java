package com.software.TPE.controller;

import com.software.TPE.config.SecurityConfig;
import com.software.TPE.service.CommentService;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.context.annotation.Import;
import org.springframework.data.mongodb.core.mapping.MongoMappingContext;
import org.springframework.security.test.context.support.WithMockUser;
import org.springframework.test.web.servlet.MockMvc;

import static org.mockito.Mockito.verifyNoInteractions;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * Suite de seguridad del Grupo 13 (SQA) para {@link CommentController}.
 * Cubre el caso CP-BE-34 de casos/casos.csv.
 */
@WebMvcTest(CommentController.class)
@Import(SecurityConfig.class)
@DisplayName("CommentController - Seguridad (CP-BE-34)")
class CommentControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @MockBean
    private CommentService commentService;

    // Ver UserControllerTest para el motivo de este mock (EnableMongoAuditing en la
    // clase principal arrastrado por @WebMvcTest).
    @MockBean(name = "mongoMappingContext")
    private MongoMappingContext mongoMappingContext;

    // Defecto PACS D-01: SecurityConfig autoriza anyRequest().permitAll(); un lector sin
    // privilegios puede eliminar comentarios ajenos en lugar de recibir 403.
    @Test
    @DisplayName("CP-BE-34 Un usuario sin privilegios no puede eliminar comentarios ajenos")
    @Tag("CP-BE-34")
    @Tag("defecto-conocido")
    @WithMockUser(roles = "READER")
    void should_return403_when_nonOwnerNonAdminDeletesComment() throws Exception {
        mockMvc.perform(delete("/api/comments/{commentId}", "c1"))
                .andExpect(status().isForbidden());

        verifyNoInteractions(commentService);
    }
}
