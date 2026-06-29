package com.incidentai.application.service.impl;

import com.incidentai.api.dto.request.LoginRequest;
import com.incidentai.api.dto.request.RegisterRequest;
import com.incidentai.api.dto.response.AuthResponse;
import com.incidentai.api.dto.response.UserResponse;
import com.incidentai.application.service.AuthService;
import org.springframework.stereotype.Service;

@Service
public class AuthServiceImpl implements AuthService {

    @Override
    public AuthResponse register(RegisterRequest request) {
        throw new UnsupportedOperationException("Auth registration not yet implemented");
    }

    @Override
    public AuthResponse login(LoginRequest request) {
        throw new UnsupportedOperationException("Auth login not yet implemented");
    }

    @Override
    public UserResponse getCurrentUser(String email) {
        throw new UnsupportedOperationException("Get current user not yet implemented");
    }
}
