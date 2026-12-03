package com.software.TPE.dto;

import jakarta.validation.constraints.NotBlank;

public record CommentRequest(
        @NotBlank(message = "El identificador de la noticia es obligatorio")
        String postId,

        // Sin @NotBlank: el servidor deriva el autor del comentario de la sesión
        // autenticada (ver CommentController.create()), ignorando lo que llegue
        // acá (D-03).
        String userId,

        String userName,

        @NotBlank(message = "El contenido del comentario es obligatorio")
        String content
) {
}
