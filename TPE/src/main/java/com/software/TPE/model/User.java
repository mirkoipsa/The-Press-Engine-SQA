package com.software.TPE.model;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;
import lombok.ToString;
import org.springframework.data.annotation.CreatedDate;
import org.springframework.data.annotation.Id;
import org.springframework.data.mongodb.core.index.Indexed;
import org.springframework.data.mongodb.core.mapping.Document;

import java.time.LocalDateTime;

@Document(collection = "users")
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class User {

    @Id
    private String id;

    private String name;

    @Indexed(unique = true)
    private String email;

    @ToString.Exclude
    private String password;

    private UserRole role;

    private UserStatus status;

    @CreatedDate
    private LocalDateTime createdAt;

    private LocalDateTime lastLoginAt;

    // D-16: cuándo y quién (id del usuario autenticado) hizo el último cambio de
    // datos del registro (alta, rol o estado). El inicio de sesión no cuenta como
    // modificación: queda en lastLoginAt, para no borrar el rastro de un cambio
    // administrativo. Se asignan en UserService, sin @LastModifiedDate, porque la
    // auditoría automática de Mongo también los movería al guardar el login.
    private LocalDateTime updatedAt;

    private String updatedBy;
}

