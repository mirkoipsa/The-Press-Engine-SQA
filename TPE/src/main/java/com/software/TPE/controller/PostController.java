package com.software.TPE.controller;

import com.software.TPE.dto.CreatePostRequest;
import com.software.TPE.dto.PostResponse;
import com.software.TPE.dto.ReviewPostRequest;
import com.software.TPE.service.PostService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/api/posts")
@RequiredArgsConstructor
public class PostController {

    private final PostService postService;

    @PreAuthorize("hasAnyRole('WRITER','ADMIN')")
    @PostMapping
    public ResponseEntity<PostResponse> create(@Valid @RequestBody CreatePostRequest request,
                                               Authentication authentication) {
        // D-03: el autor sale de la sesión verificada, nunca del cuerpo de la petición.
        CreatePostRequest verified = new CreatePostRequest(
                request.title(), request.content(), authentication.getName(),
                request.authorName(), request.category(), request.imageUrl());
        return ResponseEntity.status(HttpStatus.CREATED).body(postService.create(verified));
    }

    @GetMapping
    public ResponseEntity<List<PostResponse>> findAll() {
        return ResponseEntity.ok(postService.findAll());
    }

    @GetMapping("/publicadas")
    public ResponseEntity<List<PostResponse>> findPublished() {
        return ResponseEntity.ok(postService.findPublished());
    }

    @PreAuthorize("hasRole('ADMIN')")
    @GetMapping("/pendientes")
    public ResponseEntity<List<PostResponse>> findPending() {
        return ResponseEntity.ok(postService.findPending());
    }

    // Revisión PR #9 (Leonardo Reyes, punto 2): un WRITER solo puede listar sus
    // propias noticias; un ADMIN puede listar las de cualquiera.
    @PreAuthorize("hasRole('ADMIN') or #authorId == authentication.name")
    @GetMapping("/escritor/{authorId}")
    public ResponseEntity<List<PostResponse>> findByAuthor(@PathVariable String authorId) {
        return ResponseEntity.ok(postService.findByAuthor(authorId));
    }

    @GetMapping("/{postId}")
    public ResponseEntity<PostResponse> findById(@PathVariable String postId) {
        return ResponseEntity.ok(postService.getById(postId));
    }

    @PreAuthorize("hasRole('ADMIN')")
    @PutMapping("/{postId}")
    public ResponseEntity<PostResponse> review(@PathVariable String postId,
                                               @Valid @RequestBody ReviewPostRequest request) {
        return ResponseEntity.ok(postService.reviewPost(postId, request));
    }
}
