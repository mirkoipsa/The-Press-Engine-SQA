package com.software.TPE.controller;

import com.software.TPE.dto.WriterApplicationRequest;
import com.software.TPE.dto.WriterApplicationResponse;
import com.software.TPE.dto.WriterApplicationUpdateRequest;
import com.software.TPE.service.WriterApplicationService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/api/solicitudes")
@RequiredArgsConstructor
public class WriterApplicationController {

    private final WriterApplicationService writerApplicationService;

    @PostMapping
    public ResponseEntity<WriterApplicationResponse> create(@Valid @RequestBody WriterApplicationRequest request,
                                                             Authentication authentication) {
        // D-03: el solicitante sale de la sesión verificada, nunca del cuerpo de la
        // petición.
        WriterApplicationRequest verified = new WriterApplicationRequest(
                authentication.getName(), request.userName(), request.userEmail(), request.motivo());
        return ResponseEntity.status(HttpStatus.CREATED).body(writerApplicationService.create(verified));
    }

    @PreAuthorize("hasRole('ADMIN')")
    @GetMapping
    public ResponseEntity<List<WriterApplicationResponse>> findAll() {
        return ResponseEntity.ok(writerApplicationService.findAll());
    }

    @PreAuthorize("hasRole('ADMIN')")
    @PutMapping("/{solicitudId}")
    public ResponseEntity<WriterApplicationResponse> update(@PathVariable String solicitudId,
                                                            @Valid @RequestBody WriterApplicationUpdateRequest request) {
        return ResponseEntity.ok(writerApplicationService.updateEstado(solicitudId, request));
    }
}
