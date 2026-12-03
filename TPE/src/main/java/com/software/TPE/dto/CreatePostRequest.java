package com.software.TPE.dto;

import jakarta.validation.constraints.NotBlank;

public record CreatePostRequest(
        @NotBlank(message = "El título es obligatorio")
        String title,

        @NotBlank(message = "El contenido es obligatorio")
        String content,

        // Sin @NotBlank: el servidor deriva el autor de la sesión autenticada
        // (ver PostController.create()), ignorando lo que llegue acá (D-03).
        String authorId,

        String authorName,
        String category,
        String imageUrl
) {
}
