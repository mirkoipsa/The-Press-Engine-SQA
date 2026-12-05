package com.software.TPE.controller;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.software.TPE.config.SecurityConfig;
import com.software.TPE.dto.ReviewPostRequest;
import com.software.TPE.model.PostStatus;
import com.software.TPE.service.PostService;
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
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;

/**
 * Suite de seguridad del Grupo 13 (SQA) para {@link PostController}.
 * Cubre el caso CP-BE-27 de casos/casos.csv.
 */
@WebMvcTest(PostController.class)
@Import(SecurityConfig.class)
@DisplayName("PostController - Seguridad (CP-BE-27)")
class PostControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @MockBean
    private PostService postService;

    // Ver UserControllerTest para el motivo de este mock (EnableMongoAuditing en la
    // clase principal arrastrado por @WebMvcTest).
    @MockBean(name = "mongoMappingContext")
    private MongoMappingContext mongoMappingContext;

    @Autowired
    private ObjectMapper objectMapper;

    // Defecto PACS D-01: SecurityConfig autoriza anyRequest().permitAll(); un lector
    // autenticado puede aprobar/rechazar noticias en lugar de recibir 403.
    @Test
    @DisplayName("CP-BE-27 Un lector no puede aprobar o rechazar noticias")
    @Tag("CP-BE-27")
    @WithMockUser(roles = "READER")
    void should_return403_when_nonAdminReviewsPost() throws Exception {
        ReviewPostRequest request = new ReviewPostRequest(PostStatus.APPROVED, null, null);

        mockMvc.perform(put("/api/posts/{postId}", "p1")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(objectMapper.writeValueAsString(request)))
                .andExpect(status().isForbidden());

        verifyNoInteractions(postService);
    }

    // Regresión revisión PR #9 (Leonardo Reyes, punto 2): un WRITER no puede listar
    // las noticias de otro escritor.
    @Test
    @DisplayName("regresión PR#9: should_return403_when_writerRequestsAnotherAuthorsPosts")
    @WithMockUser(username = "w1", roles = "WRITER")
    void should_return403_when_writerRequestsAnotherAuthorsPosts() throws Exception {
        mockMvc.perform(get("/api/posts/escritor/{authorId}", "w2"))
                .andExpect(status().isForbidden());

        verifyNoInteractions(postService);
    }

    @Test
    @DisplayName("regresión PR#9: should_allowWriter_toListOwnPosts")
    @WithMockUser(username = "w1", roles = "WRITER")
    void should_allowWriter_toListOwnPosts() throws Exception {
        when(postService.findByAuthor("w1")).thenReturn(List.of());

        mockMvc.perform(get("/api/posts/escritor/{authorId}", "w1"))
                .andExpect(status().isOk());
    }

    @Test
    @DisplayName("regresión PR#9: should_allowAdmin_toListAnyAuthorsPosts")
    @WithMockUser(username = "admin1", roles = "ADMIN")
    void should_allowAdmin_toListAnyAuthorsPosts() throws Exception {
        when(postService.findByAuthor("w2")).thenReturn(List.of());

        mockMvc.perform(get("/api/posts/escritor/{authorId}", "w2"))
                .andExpect(status().isOk());
    }
}
