package com.software.TPE.service;

import com.software.TPE.dto.AdvertisementRequest;
import com.software.TPE.dto.AdvertisementResponse;
import com.software.TPE.dto.AdvertisementUpdateRequest;
import com.software.TPE.exception.BadRequestException;
import com.software.TPE.exception.ResourceNotFoundException;
import com.software.TPE.model.Advertisement;
import com.software.TPE.model.AdvertisementStatus;
import com.software.TPE.model.User;
import com.software.TPE.repository.AdvertisementRepository;
import com.software.TPE.repository.UserRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;
import java.util.List;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class AdvertisementService {

    private final AdvertisementRepository advertisementRepository;
    private final UserRepository userRepository;
    private final AuditService auditService;

    public AdvertisementResponse create(AdvertisementRequest request) {
        // D-13: evita NullPointerException si brand llega nulo; error controlado.
        if (request.brand() == null || request.brand().isBlank()) {
            throw new BadRequestException("La marca es obligatoria");
        }

        // D-03: el id y el nombre del dueño de la publicidad salen del usuario
        // autenticado (ver AdvertisementController), nunca del cuerpo de la petición.
        User user = userRepository.findById(request.userId())
                .orElseThrow(() -> new ResourceNotFoundException("Usuario no encontrado"));

        String imageUrl = request.imageUrl();
        if (imageUrl != null && imageUrl.isBlank()) {
            imageUrl = null;
        }

        Advertisement advertisement = Advertisement.builder()
                .id(UUID.randomUUID().toString())
                .brand(request.brand().trim())
                .userId(user.getId())
                .userName(user.getName())
                .description(request.description().trim())
                .imageUrl(imageUrl)
                .durationDays(request.durationDays())
                .paid(false)
                .status(AdvertisementStatus.PENDING)
                .createdAt(LocalDateTime.now())
                .updatedAt(LocalDateTime.now())
                .build();

        return toResponse(advertisementRepository.save(advertisement));
    }

    public List<AdvertisementResponse> findAll() {
        return advertisementRepository.findAll().stream()
                .map(this::toResponse)
                .toList();
    }

    public AdvertisementResponse updateStatus(String adId, AdvertisementUpdateRequest request) {
        Advertisement advertisement = advertisementRepository.findById(adId)
                .orElseThrow(() -> new ResourceNotFoundException("Publicidad no encontrada"));

        advertisement.setStatus(request.status());

        String rejectionReason = request.rejectionReason();
        if (rejectionReason != null && rejectionReason.isBlank()) {
            rejectionReason = null;
        }

        if (request.status() == AdvertisementStatus.APPROVED) {
            rejectionReason = null;
        }

        advertisement.setRejectionReason(rejectionReason);
        advertisement.setUpdatedAt(LocalDateTime.now());

        return toResponse(advertisementRepository.save(advertisement));
    }

    public void delete(String adId) {
        if (!advertisementRepository.existsById(adId)) {
            throw new ResourceNotFoundException("Publicidad no encontrada");
        }
        advertisementRepository.deleteById(adId);

        // D-05/CP-BE-40: deja constancia de quién eliminó la publicidad y cuándo.
        Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
        String actorId = authentication != null ? authentication.getName() : null;
        auditService.log(actorId, "DELETE_ADVERTISEMENT", adId);
    }

    private AdvertisementResponse toResponse(Advertisement advertisement) {
        return new AdvertisementResponse(
                advertisement.getId(),
                advertisement.getBrand(),
                advertisement.getUserId(),
                advertisement.getUserName(),
                advertisement.getDescription(),
                advertisement.getImageUrl(),
                advertisement.getDurationDays(),
                advertisement.isPaid(),
                advertisement.getStartDate(),
                advertisement.getEndDate(),
                advertisement.getStatus(),
                advertisement.getRejectionReason(),
                advertisement.getCreatedAt(),
                advertisement.getUpdatedAt()
        );
    }
}
