package com.software.TPE.service;

import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;

/**
 * Capa mínima de auditoría (D-05, CP-BE-40): registra quién hizo qué y cuándo para
 * acciones administrativas críticas. Por ahora deja constancia en el log del
 * servidor; un almacén persistente (colección Mongo dedicada) queda fuera de
 * alcance de esta corrección mínima.
 */
@Service
@Slf4j
public class AuditService {

    public void log(String actorId, String action, String entityId) {
        log.info("AUDIT action={} actorId={} entityId={} at={}", action, actorId, entityId, LocalDateTime.now());
    }
}
