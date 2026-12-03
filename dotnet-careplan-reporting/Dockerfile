FROM mcr.microsoft.com/dotnet/sdk:10.0.404 AS build
WORKDIR /src
COPY global.json Directory.Build.props ./
COPY src/CarePlan.Reporting.Api/CarePlan.Reporting.Api.csproj src/CarePlan.Reporting.Api/packages.lock.json src/CarePlan.Reporting.Api/
RUN dotnet restore src/CarePlan.Reporting.Api --locked-mode
COPY src/ src/
RUN dotnet publish src/CarePlan.Reporting.Api -c Release --no-restore -o /out /p:UseAppHost=false

FROM mcr.microsoft.com/dotnet/aspnet:10.0.15
WORKDIR /app
COPY --from=build /out ./
USER $APP_UID
ENV ASPNETCORE_HTTP_PORTS=8080
EXPOSE 8080
ENTRYPOINT ["dotnet", "CarePlan.Reporting.Api.dll"]
