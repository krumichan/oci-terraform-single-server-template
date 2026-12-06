FROM eclipse-temurin:21-jdk-jammy AS build
WORKDIR /src
COPY . .
RUN bash ./gradlew bootJar --no-daemon \
    && mkdir /out \
    && find build/libs -maxdepth 1 -name '*.jar' ! -name '*-plain.jar' -exec cp {} /out/service.jar \; \
    && test -s /out/service.jar

FROM eclipse-temurin:21-jre-jammy
WORKDIR /app
RUN useradd --system --uid 10001 --no-create-home translacat
COPY --from=build --chown=10001:10001 /out/service.jar /app/service.jar
USER 10001
ENTRYPOINT ["java","-jar","/app/service.jar"]
