package com.software.TPE.model;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;
import org.springframework.data.annotation.CreatedDate;
import org.springframework.data.annotation.Id;
import org.springframework.data.mongodb.core.mapping.Document;

import java.time.LocalDateTime;

@Document(collection = "comments")
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class Comment {
    @Id
    private String id;

    private String postId;

    private String userId;

    private String userName;

    private String content;

    @CreatedDate
    private LocalDateTime createdAt;

    // D-16: cuándo y quién (id del usuario autenticado) hizo el último cambio del
    // registro. Hoy un comentario solo se crea o se borra, así que reflejan el alta.
    private LocalDateTime updatedAt;

    private String updatedBy;
}
