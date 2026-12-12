package com.software.TPE.service;

import com.software.TPE.dto.CommentRequest;
import com.software.TPE.dto.CommentResponse;
import com.software.TPE.exception.BadRequestException;
import com.software.TPE.exception.ResourceNotFoundException;
import com.software.TPE.model.Comment;
import com.software.TPE.model.User;
import com.software.TPE.repository.CommentRepository;
import com.software.TPE.repository.PostRepository;
import com.software.TPE.repository.UserRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;
import java.util.List;
import java.util.UUID;
import java.util.regex.Pattern;

@Service
@RequiredArgsConstructor
public class CommentService {

    // D-13: quita cualquier etiqueta HTML/JS ejecutable del contenido antes de
    // persistirlo (defensa en profundidad; el frontend también escapa al renderizar).
    private static final Pattern HTML_TAG = Pattern.compile("<[^>]*>");

    private final CommentRepository commentRepository;
    private final PostRepository postRepository;
    private final UserRepository userRepository;

    public CommentResponse create(CommentRequest request) {
        if (request.content().isBlank()) {
            throw new BadRequestException("El comentario no puede estar vacío");
        }

        User user = userRepository.findById(request.userId())
                .orElseThrow(() -> new ResourceNotFoundException("Usuario no encontrado"));

        postRepository.findById(request.postId())
                .orElseThrow(() -> new ResourceNotFoundException("Noticia no encontrada"));

        LocalDateTime now = LocalDateTime.now();
        // D-16: el comentario no se edita después; el último cambio es su alta, hecha
        // por su autor (CommentController toma el userId de la sesión, no del cuerpo).
        Comment comment = Comment.builder()
                .id(UUID.randomUUID().toString())
                .postId(request.postId())
                .userId(user.getId())
                .userName(user.getName())
                .content(HTML_TAG.matcher(request.content().trim()).replaceAll(""))
                .createdAt(now)
                .updatedAt(now)
                .updatedBy(user.getId())
                .build();

        return toResponse(commentRepository.save(comment));
    }

    public List<CommentResponse> findAll() {
        return commentRepository.findAllByOrderByCreatedAtDesc().stream()
                .map(this::toResponse)
                .toList();
    }

    public List<CommentResponse> findByPost(String postId) {
        return commentRepository.findByPostIdOrderByCreatedAtAsc(postId).stream()
                .map(this::toResponse)
                .toList();
    }

    public void delete(String commentId) {
        if (!commentRepository.existsById(commentId)) {
            throw new ResourceNotFoundException("Comentario no encontrado");
        }
        commentRepository.deleteById(commentId);
    }

    private CommentResponse toResponse(Comment comment) {
        return new CommentResponse(
                comment.getId(),
                comment.getPostId(),
                comment.getUserId(),
                comment.getUserName(),
                comment.getContent(),
                comment.getCreatedAt()
        );
    }
}
