# ── Stage 1: dependency cache ─────────────────────────────────────────────────
# Fetching deps before copying source means this layer is cached as long as
# pom.xml doesn't change, even if source files change.
FROM maven:3.9-eclipse-temurin-21-alpine AS deps
WORKDIR /app
COPY pom.xml .
RUN mvn -q --no-transfer-progress dependency:go-offline -B

# ── Stage 2: build ────────────────────────────────────────────────────────────
FROM deps AS build
COPY src ./src
RUN mvn -q --no-transfer-progress -DskipTests -B package

# ── Stage 3: runtime ─────────────────────────────────────────────────────────
FROM eclipse-temurin:21-jre-alpine
LABEL org.opencontainers.image.title="IncidentAI Backend"
LABEL org.opencontainers.image.description="Spring Boot API server"

WORKDIR /app

# wget for health checks
RUN apk add --no-cache wget

# Non-root user for security
RUN addgroup -S spring && adduser -S spring -G spring
USER spring

COPY --from=build --chown=spring:spring /app/target/*.jar app.jar

EXPOSE 8080

HEALTHCHECK --interval=20s --timeout=10s --start-period=90s --retries=5 \
  CMD wget -qO- http://localhost:8081/actuator/health | grep -q UP || exit 1

ENTRYPOINT ["java", \
  "-XX:+UseContainerSupport", \
  "-XX:MaxRAMPercentage=75.0", \
  "-Djava.security.egd=file:/dev/./urandom", \
  "-jar", "app.jar"]
