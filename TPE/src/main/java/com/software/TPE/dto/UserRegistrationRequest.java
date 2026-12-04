package com.software.TPE.dto;

import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

public record UserRegistrationRequest(
        @NotBlank(message = "El nombre es obligatorio")
        String name,

        @NotBlank(message = "El correo es obligatorio")
        @Email(message = "El correo no es válido")
        // D-13: @Email de Hibernate Validator no exige un dominio con TLD (p. ej.
        // acepta "ana@mail"); este patrón sí lo exige.
        @Pattern(regexp = "^[^@\\s]+@[^@\\s]+\\.[A-Za-z]{2,}$", message = "El correo debe incluir un dominio con extensión (p. ej. .com)")
        String email,

        @NotBlank(message = "La contraseña es obligatoria")
        @Size(min = 8, message = "La contraseña debe tener al menos 8 caracteres")
        // D-13: exige al menos una mayúscula y un dígito, además de la longitud mínima.
        @Pattern(regexp = "^(?=.*[A-Z])(?=.*\\d).+$", message = "La contraseña debe incluir al menos una mayúscula y un número")
        String password
) {
}
