package com.software.TPE.service;

import com.software.TPE.dto.CommentRequest;
import com.software.TPE.dto.CommentResponse;
import com.software.TPE.exception.BadRequestException;
import com.software.TPE.model.Comment;
import com.software.TPE.model.Post;
import com.software.TPE.repository.CommentRepository;
import com.software.TPE.repository.PostRepository;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * Suite de seguridad del Grupo 13 (SQA) para {@link CommentService}.
 * Cubre los casos CP-BE-31, 32 y 33 de casos/casos.csv.
 */
@ExtendWith(MockitoExtension.class)
@DisplayName("CommentService - Seguridad (CP-BE-31 a CP-BE-33)")
class CommentServiceTest {

    @Mock
    private CommentRepository commentRepository;

    @Mock
    private PostRepository postRepository;

    private CommentService commentService;

    @BeforeEach
    void setUp() {
        commentService = new CommentService(commentRepository, postRepository);
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "   "})
    @DisplayName("CP-BE-31 Un comentario vacío o de solo espacios se rechaza")
    @Tag("CP-BE-31")
    void should_rejectBlankComment(String content) {
        CommentRequest request = new CommentRequest("post-1", "u1", "Ana", content);

        assertThatThrownBy(() -> commentService.create(request))
                .isInstanceOf(BadRequestException.class)
                .hasMessage("El comentario no puede estar vacío");

        verify(commentRepository, never()).save(any());
    }

    // Defecto PACS D-13: CommentService.create() solo aplica trim() al contenido; no
    // sanitiza ni rechaza marcado ejecutable antes de persistirlo.
    @ParameterizedTest
    @ValueSource(strings = {"<script>alert(1)</script>", "<img src=x onerror=alert(1)>"})
    @DisplayName("CP-BE-32 El contenido con marcado ejecutable se rechaza o se neutraliza")
    @Tag("CP-BE-32")
    @Tag("defecto-conocido")
    void should_sanitizeOrReject_when_commentContainsMarkup(String maliciousContent) {
        when(postRepository.findById("post-1")).thenReturn(Optional.of(Post.builder().id("post-1").build()));
        when(commentRepository.save(any(Comment.class))).thenAnswer(inv -> inv.getArgument(0));

        CommentRequest request = new CommentRequest("post-1", "u1", "Ana", maliciousContent);

        CommentResponse response = commentService.create(request);

        assertThat(response.content()).doesNotContain("<script").doesNotContain("onerror=");
    }

    // Defecto PACS D-03: CommentService no depende de UserRepository; guarda el userId y
    // userName que llegan en el request sin verificar que el usuario exista realmente.
    @Test
    @DisplayName("CP-BE-33 Un comentario de un usuario no registrado debe rechazarse")
    @Tag("CP-BE-33")
    @Tag("defecto-conocido")
    void should_rejectComment_when_userNotRegistered() {
        when(postRepository.findById("post-1")).thenReturn(Optional.of(Post.builder().id("post-1").build()));
        when(commentRepository.save(any(Comment.class))).thenAnswer(inv -> inv.getArgument(0));

        CommentRequest request = new CommentRequest("post-1", "fantasma", "Administrador", "Hola");

        assertThatThrownBy(() -> commentService.create(request)).isInstanceOf(RuntimeException.class);
    }
}
