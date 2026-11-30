package com.software.TPE.service;

import com.software.TPE.exception.BadRequestException;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.web.context.request.RequestContextHolder;
import org.springframework.web.context.request.ServletRequestAttributes;
import org.springframework.web.multipart.MultipartFile;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * Suite de seguridad del Grupo 13 (SQA) para {@link FileStorageService}.
 * Cubre los casos CP-BE-45, 46, 47 y 48 de casos/casos.csv.
 */
@DisplayName("FileStorageService - Seguridad (CP-BE-45 a CP-BE-48)")
class FileStorageServiceTest {

    private static final long FIFTY_MB = 50L * 1024 * 1024;

    @TempDir
    Path uploadDir;

    private FileStorageService fileStorageService;

    @BeforeEach
    void setUp() {
        fileStorageService = new FileStorageService(uploadDir.toString());
        // FileStorageService.store() usa ServletUriComponentsBuilder.fromCurrentContextPath(),
        // que necesita un request HTTP activo; se simula uno ya que esta prueba no pasa
        // por MockMvc.
        RequestContextHolder.setRequestAttributes(new ServletRequestAttributes(new MockHttpServletRequest()));
    }

    @AfterEach
    void tearDown() {
        RequestContextHolder.resetRequestAttributes();
    }

    @Test
    @DisplayName("CP-BE-45 Un archivo vacío se rechaza")
    @Tag("CP-BE-45")
    void should_rejectEmptyFile() {
        MockMultipartFile emptyFile = new MockMultipartFile("image", "foto.png", "image/png", new byte[0]);

        assertThatThrownBy(() -> fileStorageService.store(emptyFile))
                .isInstanceOf(BadRequestException.class)
                .hasMessage("El archivo enviado está vacío");
    }

    @ParameterizedTest
    @ValueSource(strings = {"foto.jpg", "video.mp4"})
    @DisplayName("CP-BE-46 Los tipos de archivo permitidos (jpg/png/mp4) se aceptan")
    @Tag("CP-BE-46")
    void should_acceptOnlyAllowedFileTypes(String filename) {
        MockMultipartFile file = new MockMultipartFile("image", filename, "application/octet-stream", "contenido".getBytes());

        String url = fileStorageService.store(file);

        assertThat(url).isNotBlank();
    }

    // Defecto PACS D-04: FileStorageService.store() copia la extensión del nombre
    // original sin validarla contra ninguna lista de tipos permitidos.
    @ParameterizedTest
    @ValueSource(strings = {"run.exe", "shell.jsp", "index.html", "a.png.exe"})
    @DisplayName("CP-BE-46 Los tipos de archivo no permitidos deben rechazarse")
    @Tag("CP-BE-46")
    @Tag("defecto-conocido")
    void should_rejectDisallowedFileTypes(String filename) {
        MockMultipartFile file = new MockMultipartFile("image", filename, "application/octet-stream", "contenido".getBytes());

        assertThatThrownBy(() -> fileStorageService.store(file)).isInstanceOf(BadRequestException.class);
    }

    private MultipartFile fakeSizedFile(String filename, long size) throws IOException {
        MultipartFile file = mock(MultipartFile.class);
        when(file.isEmpty()).thenReturn(false);
        when(file.getOriginalFilename()).thenReturn(filename);
        when(file.getSize()).thenReturn(size);
        when(file.getInputStream()).thenReturn(new ByteArrayInputStream("contenido".getBytes()));
        return file;
    }

    @Test
    @DisplayName("CP-BE-47 Un archivo de exactamente 50 MB se acepta")
    @Tag("CP-BE-47")
    void should_acceptFile_atExactly50MB() throws IOException {
        String url = fileStorageService.store(fakeSizedFile("foto.png", FIFTY_MB));

        assertThat(url).isNotBlank();
    }

    // Defecto PACS D-04: FileStorageService.store() no valida el tamaño del archivo en
    // ningún punto; acepta cualquier tamaño declarado por el cliente.
    @Test
    @DisplayName("CP-BE-47 Un archivo que excede 50 MB debe rechazarse")
    @Tag("CP-BE-47")
    @Tag("defecto-conocido")
    void should_rejectFile_when_sizeExceeds50MB() throws IOException {
        MultipartFile file = fakeSizedFile("foto.png", FIFTY_MB + 1);

        assertThatThrownBy(() -> fileStorageService.store(file)).isInstanceOf(BadRequestException.class);
    }

    @Test
    @DisplayName("CP-BE-48 El archivo se guarda dentro del directorio de subidas con nombre generado, ignorando rutas del nombre original")
    @Tag("CP-BE-48")
    void should_storeInsideUploadDir_when_filenameHasTraversal() throws IOException {
        MockMultipartFile file = new MockMultipartFile(
                "image", "../../etc/passwd.png", "image/png", "contenido".getBytes());

        String url = fileStorageService.store(file);

        assertThat(url).doesNotContain("..");
        String storedFileName = url.substring(url.lastIndexOf('/') + 1);
        assertThat(Files.exists(uploadDir.resolve(storedFileName))).isTrue();
        assertThat(storedFileName).endsWith(".png");
    }
}
