package com.software.TPE.model;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;
import org.springframework.data.annotation.CreatedDate;
import org.springframework.data.annotation.Id;
import org.springframework.data.annotation.LastModifiedDate;
import org.springframework.data.mongodb.core.mapping.Document;

import java.time.LocalDateTime;

@Document(collection = "posts")
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class Post {
    @Id
    private String id;

    private String title;

    private String content;

    private String authorId;

    private String authorName;

    private String category;

    private String imageUrl;

    private String feedback;

    private String deleteReason;

    private PostStatus status;

    // D-05/D-16: quién revisó la noticia (id del admin autenticado) y cuándo. Null
    // por defecto (noticias aún no revisadas); MongoDB no requiere migración de
    // esquema para sumar estos campos.
    private String reviewedBy;

    private LocalDateTime reviewedAt;

    @CreatedDate
    private LocalDateTime createdAt;

    @LastModifiedDate
    private LocalDateTime updatedAt;
}
