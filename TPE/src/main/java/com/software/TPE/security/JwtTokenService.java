package com.software.TPE.security;

import com.software.TPE.model.UserRole;
import io.jsonwebtoken.Claims;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;

import javax.crypto.SecretKey;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Date;

/**
 * Emite y valida los tokens de sesión (D-02). Lee app.jwt.secret vía
 * System.getProperty/getenv en vez de @Value para que UserService pueda seguir
 * construyéndose con "new UserService(userRepository, passwordEncoder)" en las
 * pruebas unitarias existentes, sin un ApplicationContext de Spring de por medio.
 * El valor real en producción se fija con la variable de entorno APP_JWT_SECRET;
 * no tiene valor por defecto y la app no arranca sin él (ver
 * SecurityConfig#securityFilterChain, que llama a validateConfiguredSecret()).
 */
public final class JwtTokenService {

    private static final int MIN_SECRET_LENGTH = 32;
    private static final long DEFAULT_EXPIRATION_MINUTES = 120;
    private static final String ROLE_CLAIM = "role";

    private JwtTokenService() {
    }

    public static String issue(String userId, UserRole role) {
        Instant now = Instant.now();
        Instant expiry = now.plusSeconds(resolveExpirationMinutes() * 60);
        return Jwts.builder()
                .subject(userId)
                .claim(ROLE_CLAIM, role != null ? role.name() : "")
                .issuedAt(Date.from(now))
                .expiration(Date.from(expiry))
                .signWith(signingKey())
                .compact();
    }

    public static Claims parseAndValidate(String token) {
        return Jwts.parser()
                .verifyWith(signingKey())
                .build()
                .parseSignedClaims(token)
                .getPayload();
    }

    /** Se invoca al arrancar la app para fallar rápido si el secreto no está configurado. */
    public static void validateConfiguredSecret() {
        signingKey();
    }

    private static SecretKey signingKey() {
        return Keys.hmacShaKeyFor(resolveSecret().getBytes(StandardCharsets.UTF_8));
    }

    private static String resolveSecret() {
        String secret = System.getProperty("app.jwt.secret");
        if (secret == null || secret.isBlank()) {
            secret = System.getenv("APP_JWT_SECRET");
        }
        if (secret == null || secret.length() < MIN_SECRET_LENGTH) {
            throw new IllegalStateException(
                    "app.jwt.secret debe estar definido (variable de entorno APP_JWT_SECRET) "
                            + "con al menos " + MIN_SECRET_LENGTH + " caracteres");
        }
        return secret;
    }

    private static long resolveExpirationMinutes() {
        String raw = System.getProperty("app.jwt.expiration-minutes");
        if (raw == null || raw.isBlank()) {
            raw = System.getenv("APP_JWT_EXPIRATION_MINUTES");
        }
        if (raw == null || raw.isBlank()) {
            return DEFAULT_EXPIRATION_MINUTES;
        }
        return Long.parseLong(raw.trim());
    }
}
