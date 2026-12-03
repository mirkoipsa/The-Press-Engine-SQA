package com.software.TPE.service;

import com.software.TPE.dto.CreatePostRequest;
import com.software.TPE.dto.PostResponse;
import com.software.TPE.dto.ReviewPostRequest;
import com.software.TPE.exception.BadRequestException;
import com.software.TPE.model.Post;
import com.software.TPE.model.PostStatus;
import com.software.TPE.model.User;
import com.software.TPE.model.UserRole;
import com.software.TPE.model.UserStatus;
import com.software.TPE.repository.PostRepository;
import com.software.TPE.repository.UserRepository;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.lang.reflect.Field;
import java.util.Arrays;
import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * Suite de seguridad del Grupo 13 (SQA) para {@link PostService}.
 * Cubre los casos CP-BE-23, 24, 25, 26, 28, 29 y 30 de casos/casos.csv.
 */
@ExtendWith(MockitoExtension.class)
@DisplayName("PostService - Seguridad (CP-BE-23 a CP-BE-30)")
class PostServiceTest {

    @Mock
    private PostRepository postRepository;

    @Mock
    private UserRepository userRepository;

    private PostService postService;

    @BeforeEach
    void setUp() {
        postService = new PostService(postRepository, userRepository);
    }

    private User author(String id, String name, UserRole role, UserStatus status) {
        return User.builder().id(id).name(name).role(role).status(status).build();
    }

    private CreatePostRequest createRequest(String authorId, String authorName) {
        return new CreatePostRequest("Título", "Contenido", authorId, authorName, "Categoría", null);
    }

    @Test
    @DisplayName("CP-BE-23 Toda noticia nueva queda pendiente de aprobación con fecha asignada por el sistema")
    @Tag("CP-BE-23")
    void should_createPostPending_when_authorActive() {
        when(userRepository.findById("a1")).thenReturn(Optional.of(author("a1", "Ana", UserRole.WRITER, UserStatus.ACTIVE)));
        when(postRepository.save(any(Post.class))).thenAnswer(inv -> inv.getArgument(0));

        PostResponse response = postService.create(createRequest("a1", null));

        assertThat(response.status()).isEqualTo(PostStatus.PENDING);
        assertThat(response.createdAt()).isNotNull();
    }

    @Test
    @DisplayName("CP-BE-24 Un autor suspendido no puede publicar")
    @Tag("CP-BE-24")
    void should_rejectCreate_when_authorBanned() {
        when(userRepository.findById("a1")).thenReturn(Optional.of(author("a1", "Ana", UserRole.WRITER, UserStatus.BANNED)));

        assertThatThrownBy(() -> postService.create(createRequest("a1", null)))
                .isInstanceOf(BadRequestException.class)
                .hasMessage("El usuario no puede crear publicaciones en este momento");

        verify(postRepository, never()).save(any());
    }

    // Defecto PACS D-01 (ya corregido): PostService.create() solo validaba que el
    // autor estuviera ACTIVE; no validaba su rol, así que un READER también podía
    // crear noticias sin que nada lo impidiera.
    //
    // Nota sobre este caso de prueba (test(CP-BE-25)): la redacción original incluía
    // un stub `when(postRepository.save(...))...` que, con la corrección correcta del
    // defecto (rechazar antes de llegar a guardar), queda sin usar. El propio caso en
    // casos/casos.csv exige "sin persistencia" (ver verify(never()).save(...) abajo),
    // así que ese stub era innecesario desde el principio. Con
    // @ExtendWith(MockitoExtension.class) (strict stubbing por defecto), un stub no
    // usado se reporta como UnnecessaryStubbingException y la prueba falla con un
    // error en vez de pasar, aun con la corrección correcta. Corrección acordada por
    // el equipo (Líder Funcional), 03/12/2026: se quita solo esa línea de stub; no se
    // toca assertThatThrownBy(...) ni verify(postRepository, never()).save(any()).
    @Test
    @DisplayName("CP-BE-25 Un usuario con rol READER no puede crear noticias")
    @Tag("CP-BE-25")
    void should_rejectCreate_when_authorIsReader() {
        when(userRepository.findById("a1")).thenReturn(Optional.of(author("a1", "Ana", UserRole.READER, UserStatus.ACTIVE)));

        assertThatThrownBy(() -> postService.create(createRequest("a1", null)))
                .isInstanceOf(BadRequestException.class);

        verify(postRepository, never()).save(any());
    }

    // Defecto PACS D-03: si el request trae un authorName con texto, se usa tal cual
    // (UserService.java:42 vía StringUtils.hasText), permitiendo que cualquier autor
    // "firme" la noticia con un nombre distinto al suyo.
    @Test
    @DisplayName("CP-BE-26 El nombre del autor proviene del usuario registrado, no del cuerpo de la petición")
    @Tag("CP-BE-26")
    @Tag("defecto-conocido")
    void should_useAuthorNameFromDatabase_notFromRequest() {
        when(userRepository.findById("a1")).thenReturn(Optional.of(author("a1", "Ana", UserRole.WRITER, UserStatus.ACTIVE)));
        when(postRepository.save(any(Post.class))).thenAnswer(inv -> inv.getArgument(0));

        PostResponse response = postService.create(createRequest("a1", "Administrador"));

        assertThat(response.authorName()).isEqualTo("Ana");
    }

    @Test
    @DisplayName("CP-BE-28 Al aprobar una noticia se limpian feedback y motivo de eliminación residuales")
    @Tag("CP-BE-28")
    void should_clearFeedback_when_postApproved() {
        Post post = Post.builder()
                .id("p1")
                .status(PostStatus.PENDING)
                .feedback("x")
                .deleteReason("y")
                .build();
        when(postRepository.findById("p1")).thenReturn(Optional.of(post));
        when(postRepository.save(any(Post.class))).thenAnswer(inv -> inv.getArgument(0));

        ReviewPostRequest request = new ReviewPostRequest(PostStatus.APPROVED, null, null);
        PostResponse response = postService.reviewPost("p1", request);

        assertThat(response.feedback()).isNull();
        assertThat(response.deleteReason()).isNull();
    }

    // Defecto PACS D-05/D-16: el modelo Post no registra quién revisó la noticia ni
    // cuándo (solo existe updatedAt); no hay getters "reviewedBy"/"reviewedAt" que invocar,
    // así que se verifica estructuralmente que esos campos no existen en la clase.
    @Test
    @DisplayName("CP-BE-29 La revisión de una noticia debe dejar constancia de quién la realizó y cuándo")
    @Tag("CP-BE-29")
    @Tag("defecto-conocido")
    void should_recordReviewerAndTimestamp_when_postReviewed() {
        List<String> fieldNames = Arrays.stream(Post.class.getDeclaredFields())
                .map(Field::getName)
                .toList();

        assertThat(fieldNames).contains("reviewedBy", "reviewedAt");
    }

    @Test
    @DisplayName("CP-BE-30 El listado público solo consulta noticias aprobadas")
    @Tag("CP-BE-30")
    void should_queryOnlyApprovedPosts_forPublicFeed() {
        when(postRepository.findByStatusOrderByCreatedAtDesc(PostStatus.APPROVED)).thenReturn(List.of());

        postService.findPublished();

        verify(postRepository).findByStatusOrderByCreatedAtDesc(PostStatus.APPROVED);
        verify(postRepository, never()).findByStatusOrderByCreatedAtDesc(PostStatus.PENDING);
    }
}
