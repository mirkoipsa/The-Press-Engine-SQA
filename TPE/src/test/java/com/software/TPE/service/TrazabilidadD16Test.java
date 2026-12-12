package com.software.TPE.service;

import com.software.TPE.dto.CommentRequest;
import com.software.TPE.dto.LoginRequest;
import com.software.TPE.dto.UpdateUserRoleRequest;
import com.software.TPE.dto.UserActionRequest;
import com.software.TPE.dto.UserRegistrationRequest;
import com.software.TPE.dto.WriterApplicationRequest;
import com.software.TPE.dto.WriterApplicationUpdateRequest;
import com.software.TPE.model.Comment;
import com.software.TPE.model.Post;
import com.software.TPE.model.User;
import com.software.TPE.model.UserRole;
import com.software.TPE.model.UserStatus;
import com.software.TPE.model.WriterApplication;
import com.software.TPE.model.WriterApplicationStatus;
import com.software.TPE.repository.CommentRepository;
import com.software.TPE.repository.PostRepository;
import com.software.TPE.repository.UserRepository;
import com.software.TPE.repository.WriterApplicationRepository;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;

import java.lang.reflect.Field;
import java.time.LocalDateTime;
import java.util.Arrays;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * Pruebas de confirmación del defecto D-16 (SCRUM-71): User, Comment y
 * WriterApplication deben registrar cuándo (updatedAt) y quién (updatedBy) hizo
 * el último cambio del registro.
 *
 * casos/casos.csv no tiene un caso para estas tres entidades (CP-BE-29 cubre D-16
 * solo en Post), por eso estas pruebas se identifican con el defecto y no con un
 * id CP-BE-nn.
 */
@ExtendWith(MockitoExtension.class)
@DisplayName("D-16 Trazabilidad: updatedAt y updatedBy en User, Comment y WriterApplication")
class TrazabilidadD16Test {

    private static final String ADMIN_ID = "admin-1";

    @Mock
    private UserRepository userRepository;

    @Mock
    private CommentRepository commentRepository;

    @Mock
    private PostRepository postRepository;

    @Mock
    private WriterApplicationRepository writerApplicationRepository;

    private final PasswordEncoder passwordEncoder = new BCryptPasswordEncoder();

    private UserService userService;
    private CommentService commentService;
    private WriterApplicationService writerApplicationService;

    @BeforeEach
    void setUp() {
        userService = new UserService(userRepository, passwordEncoder);
        commentService = new CommentService(commentRepository, postRepository, userRepository);
        writerApplicationService = new WriterApplicationService(writerApplicationRepository, userRepository);
    }

    @AfterEach
    void clearSecurityContext() {
        SecurityContextHolder.clearContext();
    }

    private static void authenticateAs(String userId) {
        SecurityContextHolder.getContext().setAuthentication(
                new UsernamePasswordAuthenticationToken(userId, "n/a"));
    }

    private static User reader(String id) {
        return User.builder().id(id).name("Ana").email("ana@mail.com")
                .role(UserRole.READER).status(UserStatus.ACTIVE).build();
    }

    // --- Modelo ---------------------------------------------------------------

    @ParameterizedTest(name = "{0} declara updatedAt y updatedBy")
    @ValueSource(classes = {User.class, Comment.class, WriterApplication.class})
    @DisplayName("D-16 Las tres entidades declaran updatedAt y updatedBy")
    @Tag("D-16")
    void should_declareTraceabilityFields(Class<?> entity) {
        assertThat(Arrays.stream(entity.getDeclaredFields()).map(Field::getName))
                .contains("updatedAt", "updatedBy");
    }

    // --- User -----------------------------------------------------------------

    @Test
    @DisplayName("D-16 Cambiar el rol de un usuario registra al administrador y la fecha")
    @Tag("D-16")
    void should_recordAdminAndTime_when_roleChanged() {
        when(userRepository.findById("u1")).thenReturn(Optional.of(reader("u1")));
        when(userRepository.save(any(User.class))).thenAnswer(inv -> inv.getArgument(0));
        authenticateAs(ADMIN_ID);
        LocalDateTime before = LocalDateTime.now();

        userService.updateRole("u1", new UpdateUserRoleRequest(UserRole.WRITER));

        ArgumentCaptor<User> saved = ArgumentCaptor.forClass(User.class);
        verify(userRepository).save(saved.capture());
        assertThat(saved.getValue().getUpdatedBy()).isEqualTo(ADMIN_ID);
        assertThat(saved.getValue().getUpdatedAt()).isNotNull().isAfterOrEqualTo(before);
    }

    @Test
    @DisplayName("D-16 Suspender a un usuario registra al administrador y la fecha")
    @Tag("D-16")
    void should_recordAdminAndTime_when_userBanned() {
        when(userRepository.findById("u1")).thenReturn(Optional.of(reader("u1")));
        when(userRepository.save(any(User.class))).thenAnswer(inv -> inv.getArgument(0));
        authenticateAs(ADMIN_ID);
        LocalDateTime before = LocalDateTime.now();

        userService.applyAction("u1", new UserActionRequest("ban"));

        ArgumentCaptor<User> saved = ArgumentCaptor.forClass(User.class);
        verify(userRepository).save(saved.capture());
        assertThat(saved.getValue().getStatus()).isEqualTo(UserStatus.BANNED);
        assertThat(saved.getValue().getUpdatedBy()).isEqualTo(ADMIN_ID);
        assertThat(saved.getValue().getUpdatedAt()).isNotNull().isAfterOrEqualTo(before);
    }

    @Test
    @DisplayName("D-16 El registro de una cuenta deja a la propia persona como último en modificarla")
    @Tag("D-16")
    void should_recordSelfAsUpdater_when_userRegisters() {
        when(userRepository.findByEmail("ana@mail.com")).thenReturn(Optional.empty());
        when(userRepository.save(any(User.class))).thenAnswer(inv -> inv.getArgument(0));

        userService.register(new UserRegistrationRequest("Ana", "ana@mail.com", "Abcdef12"));

        ArgumentCaptor<User> saved = ArgumentCaptor.forClass(User.class);
        verify(userRepository).save(saved.capture());
        assertThat(saved.getValue().getUpdatedBy()).isEqualTo(saved.getValue().getId());
        assertThat(saved.getValue().getUpdatedAt()).isEqualTo(saved.getValue().getCreatedAt());
    }

    // Regresión: el inicio de sesión guarda lastLoginAt, pero no debe borrar el
    // rastro del último cambio administrativo sobre la cuenta.
    @Test
    @DisplayName("D-16 Iniciar sesión no reemplaza updatedAt ni updatedBy")
    @Tag("D-16")
    void should_keepLastUpdate_when_userLogsIn() {
        LocalDateTime adminChange = LocalDateTime.of(2026, 12, 1, 10, 0);
        User user = reader("u1");
        user.setPassword(passwordEncoder.encode("Abcdef12"));
        user.setUpdatedAt(adminChange);
        user.setUpdatedBy(ADMIN_ID);
        when(userRepository.findByEmail("ana@mail.com")).thenReturn(Optional.of(user));

        userService.login(new LoginRequest("ana@mail.com", "Abcdef12"));

        assertThat(user.getLastLoginAt()).isNotNull();
        assertThat(user.getUpdatedAt()).isEqualTo(adminChange);
        assertThat(user.getUpdatedBy()).isEqualTo(ADMIN_ID);
    }

    // --- Comment --------------------------------------------------------------

    @Test
    @DisplayName("D-16 Un comentario nuevo registra a su autor y la fecha como último cambio")
    @Tag("D-16")
    void should_recordAuthorAndTime_when_commentCreated() {
        when(userRepository.findById("u1")).thenReturn(Optional.of(reader("u1")));
        when(postRepository.findById("p1")).thenReturn(Optional.of(Post.builder().id("p1").build()));
        when(commentRepository.save(any(Comment.class))).thenAnswer(inv -> inv.getArgument(0));

        commentService.create(new CommentRequest("p1", "u1", "Ana", "Buen artículo"));

        ArgumentCaptor<Comment> saved = ArgumentCaptor.forClass(Comment.class);
        verify(commentRepository).save(saved.capture());
        assertThat(saved.getValue().getUpdatedBy()).isEqualTo("u1");
        assertThat(saved.getValue().getUpdatedAt()).isNotNull().isEqualTo(saved.getValue().getCreatedAt());
    }

    // --- WriterApplication ----------------------------------------------------

    @Test
    @DisplayName("D-16 Una solicitud nueva registra al solicitante y la fecha como último cambio")
    @Tag("D-16")
    void should_recordApplicantAndTime_when_applicationCreated() {
        when(userRepository.findById("u1")).thenReturn(Optional.of(reader("u1")));
        when(writerApplicationRepository.findByUserIdAndEstadoIn(any(), any())).thenReturn(Optional.empty());
        when(writerApplicationRepository.save(any(WriterApplication.class))).thenAnswer(inv -> inv.getArgument(0));

        writerApplicationService.create(new WriterApplicationRequest("u1", "Ana", "ana@mail.com", "Quiero escribir"));

        ArgumentCaptor<WriterApplication> saved = ArgumentCaptor.forClass(WriterApplication.class);
        verify(writerApplicationRepository).save(saved.capture());
        assertThat(saved.getValue().getUpdatedBy()).isEqualTo("u1");
        assertThat(saved.getValue().getUpdatedAt()).isNotNull().isEqualTo(saved.getValue().getFechaSolicitud());
    }

    @Test
    @DisplayName("D-16 Decidir una solicitud registra al administrador y la fecha")
    @Tag("D-16")
    void should_recordAdminAndTime_when_applicationDecided() {
        WriterApplication pending = WriterApplication.builder()
                .id("s1").userId("u1").userName("Ana").userEmail("ana@mail.com").motivo("Quiero escribir")
                .estado(WriterApplicationStatus.PENDIENTE)
                .fechaSolicitud(LocalDateTime.of(2026, 12, 1, 9, 0))
                .updatedAt(LocalDateTime.of(2026, 12, 1, 9, 0)).updatedBy("u1")
                .build();
        when(writerApplicationRepository.findById("s1")).thenReturn(Optional.of(pending));
        when(writerApplicationRepository.save(any(WriterApplication.class))).thenAnswer(inv -> inv.getArgument(0));
        authenticateAs(ADMIN_ID);
        LocalDateTime before = LocalDateTime.now();

        writerApplicationService.updateEstado("s1", new WriterApplicationUpdateRequest(WriterApplicationStatus.APROBADA));

        ArgumentCaptor<WriterApplication> saved = ArgumentCaptor.forClass(WriterApplication.class);
        verify(writerApplicationRepository).save(saved.capture());
        assertThat(saved.getValue().getEstado()).isEqualTo(WriterApplicationStatus.APROBADA);
        assertThat(saved.getValue().getUpdatedBy()).isEqualTo(ADMIN_ID);
        assertThat(saved.getValue().getUpdatedAt()).isAfterOrEqualTo(before);
    }
}
