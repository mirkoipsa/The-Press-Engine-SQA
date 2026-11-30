package com.software.TPE.service;

import com.software.TPE.dto.WriterApplicationRequest;
import com.software.TPE.dto.WriterApplicationResponse;
import com.software.TPE.exception.BadRequestException;
import com.software.TPE.model.User;
import com.software.TPE.model.UserRole;
import com.software.TPE.model.UserStatus;
import com.software.TPE.model.WriterApplication;
import com.software.TPE.model.WriterApplicationStatus;
import com.software.TPE.repository.UserRepository;
import com.software.TPE.repository.WriterApplicationRepository;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.EnumSource;
import org.mockito.ArgumentCaptor;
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
 * Suite de seguridad del Grupo 13 (SQA) para {@link WriterApplicationService}.
 * Cubre los casos CP-BE-41, 42 y 43 de casos/casos.csv.
 */
@ExtendWith(MockitoExtension.class)
@DisplayName("WriterApplicationService - Seguridad (CP-BE-41 a CP-BE-43)")
class WriterApplicationServiceTest {

    @Mock
    private WriterApplicationRepository writerApplicationRepository;

    @Mock
    private UserRepository userRepository;

    private WriterApplicationService writerApplicationService;

    @BeforeEach
    void setUp() {
        writerApplicationService = new WriterApplicationService(writerApplicationRepository, userRepository);
    }

    private User user(UserRole role) {
        return User.builder().id("u1").name("Ana").email("ana@mail.com").role(role).status(UserStatus.ACTIVE).build();
    }

    private WriterApplicationRequest requestFor(String userId) {
        return new WriterApplicationRequest(userId, "Ana", "ana@mail.com", "Quiero escribir");
    }

    @ParameterizedTest
    @EnumSource(value = UserRole.class, names = {"WRITER", "ADMIN"})
    @DisplayName("CP-BE-41 Quien ya es escritor o administrador no puede solicitar el rol otra vez")
    @Tag("CP-BE-41")
    void should_rejectApplication_when_userAlreadyWriterOrAdmin(UserRole role) {
        when(userRepository.findById("u1")).thenReturn(Optional.of(user(role)));

        assertThatThrownBy(() -> writerApplicationService.create(requestFor("u1")))
                .isInstanceOf(BadRequestException.class)
                .hasMessage("El usuario ya cuenta con privilegios para escribir");

        verify(writerApplicationRepository, never()).save(any());
    }

    @Test
    @DisplayName("CP-BE-42 No se acumulan solicitudes pendientes duplicadas del mismo usuario")
    @Tag("CP-BE-42")
    void should_rejectApplication_when_pendingApplicationExists() {
        when(userRepository.findById("u1")).thenReturn(Optional.of(user(UserRole.READER)));
        when(writerApplicationRepository.findByUserIdAndEstadoIn(eqUserId(), eqPendienteList()))
                .thenReturn(Optional.of(WriterApplication.builder().id("w1").userId("u1").build()));

        assertThatThrownBy(() -> writerApplicationService.create(requestFor("u1")))
                .isInstanceOf(BadRequestException.class)
                .hasMessage("Ya tienes una solicitud pendiente de revisión");

        verify(writerApplicationRepository, never()).save(any());
    }

    // Defecto PACS D-03: WriterApplicationService.create() guarda userName/userEmail tal
    // como llegan en el request (líneas 52-53), sin tomarlos del usuario real en BD.
    @Test
    @DisplayName("CP-BE-43 El nombre y correo de la solicitud provienen del usuario registrado, no del cuerpo")
    @Tag("CP-BE-43")
    @Tag("defecto-conocido")
    void should_useIdentityFromDatabase_inApplication() {
        when(userRepository.findById("u1")).thenReturn(Optional.of(user(UserRole.READER)));
        when(writerApplicationRepository.findByUserIdAndEstadoIn(eqUserId(), eqPendienteList()))
                .thenReturn(Optional.empty());
        when(writerApplicationRepository.save(any(WriterApplication.class))).thenAnswer(inv -> inv.getArgument(0));

        WriterApplicationRequest request = new WriterApplicationRequest("u1", "Otro", "otro@mail.com", "Motivo");
        writerApplicationService.create(request);

        ArgumentCaptor<WriterApplication> captor = ArgumentCaptor.forClass(WriterApplication.class);
        verify(writerApplicationRepository).save(captor.capture());
        assertThat(captor.getValue().getUserName()).isEqualTo("Ana");
        assertThat(captor.getValue().getUserEmail()).isEqualTo("ana@mail.com");
    }

    private String eqUserId() {
        return "u1";
    }

    private java.util.List<WriterApplicationStatus> eqPendienteList() {
        return java.util.List.of(WriterApplicationStatus.PENDIENTE);
    }
}
