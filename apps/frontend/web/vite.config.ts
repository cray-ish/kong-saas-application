import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// `npm run dev` talks to services running on localhost (see docker-compose ports).
// In the container, nginx does the same routing (see nginx.conf); later, Kong does.
const flights = process.env.FLIGHTS_URL ?? "http://localhost:8101";
const hotels = process.env.HOTELS_URL ?? "http://localhost:8201";
const bookings = process.env.BOOKINGS_URL ?? "http://localhost:8301";
// Smart search talks to Kong's AI Gateway (act 4 onward); there is no AI behind the plain services.
const kong = process.env.KONG_URL ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api/flights": flights,
      "/api/airports": flights,
      "/api/hotels": hotels,
      "/api/bookings": bookings,
      "/ai": kong,
      "/auth": kong, // Keycloak sign-in, served through Kong
    },
  },
});
