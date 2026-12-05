package com.software.TPE.controller;

import com.software.TPE.dto.AdvertisementRequest;
import com.software.TPE.dto.AdvertisementResponse;
import com.software.TPE.dto.AdvertisementUpdateRequest;
import com.software.TPE.service.AdvertisementService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/api/advertisements")
@RequiredArgsConstructor
public class AdvertisementController {

    private final AdvertisementService advertisementService;

    @PostMapping
    public ResponseEntity<AdvertisementResponse> create(@Valid @RequestBody AdvertisementRequest request,
                                                        Authentication authentication) {
        // D-03: el dueño de la publicidad sale de la sesión verificada, nunca del
        // cuerpo de la petición (igual que en comentarios y noticias).
        AdvertisementRequest verified = new AdvertisementRequest(
                request.brand(), authentication.getName(), request.userName(),
                request.description(), request.imageUrl(), request.durationDays());
        return ResponseEntity.status(HttpStatus.CREATED).body(advertisementService.create(verified));
    }

    @GetMapping
    public ResponseEntity<List<AdvertisementResponse>> findAll() {
        return ResponseEntity.ok(advertisementService.findAll());
    }

    @PreAuthorize("hasRole('ADMIN')")
    @PutMapping("/{adId}")
    public ResponseEntity<AdvertisementResponse> update(@PathVariable String adId,
                                                        @Valid @RequestBody AdvertisementUpdateRequest request) {
        return ResponseEntity.ok(advertisementService.updateStatus(adId, request));
    }

    @PreAuthorize("hasRole('ADMIN')")
    @DeleteMapping("/{adId}")
    public ResponseEntity<Void> delete(@PathVariable String adId) {
        advertisementService.delete(adId);
        return ResponseEntity.noContent().build();
    }
}
