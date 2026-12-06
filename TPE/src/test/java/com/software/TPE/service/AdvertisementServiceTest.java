package com.software.TPE.service;

import com.software.TPE.dto.AdvertisementRequest;
import com.software.TPE.dto.AdvertisementResponse;
import com.software.TPE.exception.BadRequestException;
import com.software.TPE.exception.ResourceNotFoundException;
import com.software.TPE.model.Advertisement;
import com.software.TPE.model.User;
import com.software.TPE.repository.AdvertisementRepository;
import com.software.TPE.repository.UserRepository;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.context.SecurityContextHolder;

import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * Suite de seguridad del Grupo 13 (SQA) para {@link AdvertisementService}.
 * Cubre los casos CP-BE-36, CP-BE-37 y CP-BE-40 de casos/casos.csv.
 */
@ExtendWith(MockitoExtension.class)
@DisplayName("AdvertisementService - Seguridad (CP-BE-36, CP-BE-37, CP-BE-40)")
class AdvertisementServiceTest {

    @Mock
    private AdvertisementRepository advertisementRepository;

    // D-03: caso nuevo (no existía en la suite); AdvertisementService.create() no
    // tenía antes ningún colaborador para resolver el dueño autenticado. Se agregó
    // UserRepository como dependencia por constructor (ver @BeforeEach).
    @Mock
    private UserRepository userRepository;

    @Mock
    private AuditService auditService;

    private AdvertisementService advertisementService;

    @BeforeEach
    void setUp() {
        advertisementService = new AdvertisementService(advertisementRepository, userRepository, auditService);
    }

    @AfterEach
    void clearSecurityContext() {
        SecurityContextHolder.clearContext();
    }

    private AdvertisementRequest requestWithBrand(String brand) {
        return new AdvertisementRequest(brand, "u1", "Ana", "Descripción", null, 5);
    }

    @Test
    @DisplayName("CP-BE-36 Toda publicidad nueva nace sin pagar y pendiente de aprobación")
    @Tag("CP-BE-36")
    void should_createAdPendingUnpaid() {
        when(userRepository.findById("u1"))
                .thenReturn(Optional.of(User.builder().id("u1").name("Ana").build()));
        when(advertisementRepository.save(any(Advertisement.class))).thenAnswer(inv -> inv.getArgument(0));

        AdvertisementResponse response = advertisementService.create(requestWithBrand("Marca"));

        assertThat(response.paid()).isFalse();
        assertThat(response.status()).isEqualTo(com.software.TPE.model.AdvertisementStatus.PENDING);
    }

    // Defecto PACS D-13: AdvertisementService.create() llama a request.brand().trim()
    // directamente; si brand es null, lanza NullPointerException en lugar de un error
    // de validación controlado.
    @Test
    @DisplayName("CP-BE-37 Un campo nulo produce un error controlado, no un NullPointerException")
    @Tag("CP-BE-37")
    void should_throwBadRequest_when_brandIsNull() {
        assertThatThrownBy(() -> advertisementService.create(requestWithBrand(null)))
                .isInstanceOf(BadRequestException.class);
    }

    // D-05: caso nuevo (no existía en la suite); AdvertisementService.delete() no
    // tenía antes ningún colaborador de auditoría que mockear. Se agregó
    // AuditService como dependencia por constructor (ver @BeforeEach).
    @Test
    @DisplayName("CP-BE-40 Eliminar una publicidad deja registro de quién y cuándo")
    @Tag("CP-BE-40")
    void should_auditDeletion_when_adDeleted() {
        when(advertisementRepository.existsById("ad-1")).thenReturn(true);
        SecurityContextHolder.getContext().setAuthentication(
                new UsernamePasswordAuthenticationToken("user-42", "n/a"));

        advertisementService.delete("ad-1");

        verify(auditService).log(eq("user-42"), eq("DELETE_ADVERTISEMENT"), eq("ad-1"));
    }

    // Regresión revisión PR #9 (Leonardo Reyes, D-03 incompleto): el userId y el
    // userName del cuerpo de la petición ya no determinan el dueño de la publicidad;
    // el id viene de la sesión verificada (AdvertisementController) y el nombre se
    // resuelve siempre desde la base de datos, igual que en comentarios y noticias.
    @Test
    @DisplayName("regresión PR#9: should_resolveOwnerFromDatabase_ignoringBodyUserName")
    void should_resolveOwnerFromDatabase_ignoringBodyUserName() {
        AdvertisementRequest spoofed = new AdvertisementRequest(
                "Marca", "u1", "Nombre Falso Suplantando A Otro Usuario", "Descripción", null, 5);
        when(userRepository.findById("u1"))
                .thenReturn(Optional.of(User.builder().id("u1").name("Ana Real").build()));
        when(advertisementRepository.save(any(Advertisement.class))).thenAnswer(inv -> inv.getArgument(0));

        AdvertisementResponse response = advertisementService.create(spoofed);

        assertThat(response.userId()).isEqualTo("u1");
        assertThat(response.userName()).isEqualTo("Ana Real");
    }

    @Test
    @DisplayName("regresión PR#9: should_rejectAdvertisement_when_authenticatedUserDoesNotExist")
    void should_rejectAdvertisement_when_authenticatedUserDoesNotExist() {
        when(userRepository.findById("u1")).thenReturn(Optional.empty());

        assertThatThrownBy(() -> advertisementService.create(requestWithBrand("Marca")))
                .isInstanceOf(ResourceNotFoundException.class);
    }
}
