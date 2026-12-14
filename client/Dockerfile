# Web GUI: build the Vite/React app, then serve it with nginx, which also
# forwards the controller's paths so the browser sees one origin (the same
# arrangement the Vite dev server uses; see vite.config.ts).
#   docker build -t dos-client client/

FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
# The nginx image renders /etc/nginx/templates/*.template with envsubst at
# start-up, so CONTROLLER_URL can differ between Compose and Kubernetes.
ENV CONTROLLER_URL=http://controller:8080 \
    NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1
