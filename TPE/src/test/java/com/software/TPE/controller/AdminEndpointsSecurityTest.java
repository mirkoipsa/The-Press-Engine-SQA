package com.software.TPE.controller;

import com.software.TPE.config.SecurityConfig;
import com.software.TPE.service.PostService;
import com.software.TPE.service.UserService;
import com.software.TPE.service.WriterApplicationService;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.context.annotation.Import;
import org.springframework.data.mongodb.core.mapping.MongoMappingContext;
import org.springframework.test.web.servlet.MockMvc;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * Suite de seguridad del Grupo 13 (SQA) para los endpoints administrativos.
 * Cubre el caso CP-BE-49 de casos/casos.csv.
 */
@WebMvcTest(controllers = {UserController.class, PostController.class, WriterApplicationController.class})
@Import(SecurityConfig.class)
@DisplayName("Endpoints administrativos - Seguridad (CP-BE-49)")
class AdminEndpointsSecurityTest {

    @Autowired
    private MockMvc mockMvc;

    @MockBean
    private UserService userService;

    @MockBean
    private PostService postService;

    @MockBean
    private WriterApplicationService writerApplicationService;

    // Ver UserControllerTest para el motivo de este mock (EnableMongoAuditing en la
    // clase principal arrastrado por @WebMvcTest).
    @MockBean(name = "mongoMappingContext")
    private MongoMappingContext mongoMappingContext;

    // Defecto PACS D-01: SecurityConfig autoriza anyRequest().permitAll(); estos
    // endpoints administrativos responden 200 sin exigir autenticación.
    @ParameterizedTest
    @ValueSource(strings = {"/api/users", "/api/posts/pendientes", "/api/solicitudes"})
    @DisplayName("CP-BE-49 Los endpoints administrativos exigen autenticación")
    @Tag("CP-BE-49")
    @Tag("defecto-conocido")
    void should_return401_when_adminEndpointsWithoutAuthentication(String path) throws Exception {
        mockMvc.perform(get(path)).andExpect(status().isUnauthorized());
    }
}
