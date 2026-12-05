package com.software.TPE.controller;

import com.software.TPE.dto.CommentRequest;
import com.software.TPE.dto.CommentResponse;
import com.software.TPE.service.CommentService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/api/comments")
@RequiredArgsConstructor
public class CommentController {

    private final CommentService commentService;

    @PostMapping
    public ResponseEntity<CommentResponse> create(@Valid @RequestBody CommentRequest request,
                                                  Authentication authentication) {
        // D-03: el autor del comentario sale de la sesión verificada, nunca del
        // cuerpo de la petición.
        CommentRequest verified = new CommentRequest(
                request.postId(), authentication.getName(), request.userName(), request.content());
        return ResponseEntity.status(HttpStatus.CREATED).body(commentService.create(verified));
    }

    @GetMapping
    public ResponseEntity<List<CommentResponse>> findAll(@RequestParam(required = false) String postId) {
        if (postId != null && !postId.isBlank()) {
            return ResponseEntity.ok(commentService.findByPost(postId));
        }
        return ResponseEntity.ok(commentService.findAll());
    }

    @PreAuthorize("hasRole('ADMIN')")
    @DeleteMapping("/{commentId}")
    public ResponseEntity<Void> delete(@PathVariable String commentId) {
        commentService.delete(commentId);
        return ResponseEntity.noContent().build();
    }
}
