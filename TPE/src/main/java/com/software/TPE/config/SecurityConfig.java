package com.software.TPE.config;
import com.software.TPE.security.JwtAuthenticationFilter;
import com.software.TPE.security.JwtTokenService;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.security.config.Customizer;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.authentication.HttpStatusEntryPoint;
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.CorsConfigurationSource;
import org.springframework.web.cors.UrlBasedCorsConfigurationSource;

import java.util.List;

@Configuration
@EnableMethodSecurity
public class SecurityConfig {

    @Bean
    public SecurityFilterChain securityFilterChain(HttpSecurity http) throws Exception {
        // Falla rápido al arrancar si app.jwt.secret no está configurado o es
        // demasiado corto (ver JwtTokenService). Se valida acá porque este bean se
        // crea siempre al levantar el contexto, tanto en la app real como en los
        // @WebMvcTest que importan SecurityConfig.
        JwtTokenService.validateConfiguredSecret();

        http
                .csrf(csrf -> csrf.disable())
                .cors(Customizer.withDefaults())
                .authorizeHttpRequests(auth -> auth
                        .requestMatchers(HttpMethod.OPTIONS, "/**").permitAll()
                        .requestMatchers(HttpMethod.POST, "/api/users/login", "/api/users/register").permitAll()
                        // D-04 (subida de archivos) sigue pendiente: se restringe en su propio commit.
                        .requestMatchers(HttpMethod.POST, "/api/upload").permitAll()
                        .requestMatchers(HttpMethod.GET, "/uploads/**").permitAll()
                        // Lecturas públicas del feed. Los sub-recursos administrativos
                        // (pendientes, por escritor, etc.) quedan restringidos vía
                        // @PreAuthorize en el controlador correspondiente, que se evalúa
                        // igual aunque esta regla de ruta sea permissiva.
                        .requestMatchers(HttpMethod.GET, "/api/posts/**", "/api/comments", "/api/advertisements")
                        .permitAll()
                        // Resto: exige autenticación como mínimo; los roles específicos
                        // (ADMIN, WRITER) se aplican con @PreAuthorize en cada controlador.
                        .anyRequest().authenticated()
                )
                .exceptionHandling(ex -> ex
                        // Sin token (o token inválido/expirado) -> 401, nunca 403.
                        .authenticationEntryPoint(new HttpStatusEntryPoint(HttpStatus.UNAUTHORIZED))
                )
                .addFilterBefore(new JwtAuthenticationFilter(), UsernamePasswordAuthenticationFilter.class);

        return http.build();
    }

    @Bean
    public PasswordEncoder passwordEncoder() {
        return new BCryptPasswordEncoder();
    }

    @Bean
    public CorsConfigurationSource corsConfigurationSource() {
        CorsConfiguration configuration = new CorsConfiguration();
        configuration.setAllowedOrigins(List.of("http://localhost:3000"));
        configuration.setAllowedMethods(List.of("GET", "POST", "PUT", "DELETE", "OPTIONS"));
        configuration.setAllowedHeaders(List.of("*"));
        configuration.setAllowCredentials(true);

        UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
        source.registerCorsConfiguration("/**", configuration);
        return source;
    }
}
