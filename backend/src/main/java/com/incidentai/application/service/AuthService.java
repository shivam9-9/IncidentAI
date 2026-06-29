package com.incidentai.application.service;

import com.incidentai.api.dto.request.LoginRequest;
import com.incidentai.api.dto.request.RegisterRequest;
import com.incidentai.api.dto.response.AuthResponse;
import com.incidentai.api.dto.response.UserResponse;

public interface AuthService {

    AuthResponse register(RegisterRequest request);

    AuthResponse login(LoginRequest request);

    UserResponse getCurrentUser(String email);
}
