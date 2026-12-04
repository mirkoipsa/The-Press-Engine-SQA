package com.software.TPE.service;

import com.software.TPE.dto.AdvertisementRequest;
import com.software.TPE.dto.AdvertisementResponse;
import com.software.TPE.exception.BadRequestException;
import com.software.TPE.model.Advertisement;
import com.software.TPE.repository.AdvertisementRepository;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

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

    @Mock
    private AuditService auditService;

    private AdvertisementService advertisementService;

    @BeforeEach
    void setUp() {
        advertisementService = new AdvertisementService(advertisementRepository, auditService);
    }

    private AdvertisementRequest requestWithBrand(String brand) {
        return new AdvertisementRequest(brand, "u1", "Ana", "Descripción", null, 5);
    }

    @Test
    @DisplayName("CP-BE-36 Toda publicidad nueva nace sin pagar y pendiente de aprobación")
    @Tag("CP-BE-36")
    void should_createAdPendingUnpaid() {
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

        advertisementService.delete("ad-1");

        verify(auditService).log(any(), eq("DELETE_ADVERTISEMENT"), eq("ad-1"));
    }
}
