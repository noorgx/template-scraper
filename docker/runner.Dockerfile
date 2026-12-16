FROM rust:1-slim AS build
WORKDIR /src
COPY runner/Cargo.toml runner/Cargo.lock* ./
COPY runner/src ./src
RUN cargo build --release

FROM debian:trixie-slim
RUN useradd -r runner
COPY --from=build /src/target/release/template-runner /usr/local/bin/template-runner
USER runner
ENTRYPOINT ["template-runner"]
