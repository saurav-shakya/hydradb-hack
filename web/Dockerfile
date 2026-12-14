FROM node:20-alpine AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Next bakes rewrites in at build time: /api/* goes to this address.
ARG WIREPATH_API_URL=http://api:8000
ENV WIREPATH_API_URL=$WIREPATH_API_URL
RUN npm run build

# Standalone output: the server, its traced dependencies, and the compiled config.
FROM node:20-alpine
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
COPY --from=build /app/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
