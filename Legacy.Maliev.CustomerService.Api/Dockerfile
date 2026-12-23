# syntax=docker/dockerfile:1.7
FROM mcr.microsoft.com/dotnet/sdk:11.0.101@sha256:d50f6bd1a60bcc7a16eb0ea542e5663a7ddba5308a35f106c53e5c4465873831 AS build
WORKDIR /src
ENV GITHUB_ACTIONS=false
COPY nuget.config Directory.Build.props ./
COPY .dependencies/ .dependencies/
COPY Legacy.Maliev.CustomerService.Api/Legacy.Maliev.CustomerService.Api.csproj Legacy.Maliev.CustomerService.Api/
COPY Legacy.Maliev.CustomerService.Application/Legacy.Maliev.CustomerService.Application.csproj Legacy.Maliev.CustomerService.Application/
COPY Legacy.Maliev.CustomerService.Domain/Legacy.Maliev.CustomerService.Domain.csproj Legacy.Maliev.CustomerService.Domain/
COPY Legacy.Maliev.CustomerService.Data/Legacy.Maliev.CustomerService.Data.csproj Legacy.Maliev.CustomerService.Data/
RUN dotnet restore Legacy.Maliev.CustomerService.Api/Legacy.Maliev.CustomerService.Api.csproj \
    -p:MalievWorkspaceRoot=/src/.dependencies
COPY . .
RUN dotnet publish Legacy.Maliev.CustomerService.Api/Legacy.Maliev.CustomerService.Api.csproj \
    --configuration Release --no-restore --output /app /p:UseAppHost=false \
    -p:MalievWorkspaceRoot=/src/.dependencies

FROM mcr.microsoft.com/dotnet/aspnet:11.0.1@sha256:7307feb1b08419ff3d001b9f0280fbc090f5ec31f8de3caddac5b460e9e284a9 AS runtime
WORKDIR /app
COPY --from=build --chown=$APP_UID:$APP_UID /app .
USER $APP_UID
EXPOSE 8080
ENV ASPNETCORE_URLS=http://+:8080
ENTRYPOINT ["dotnet", "Legacy.Maliev.CustomerService.Api.dll"]
