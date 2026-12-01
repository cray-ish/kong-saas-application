import { Route, Routes } from "react-router";

import { Layout } from "./components/Layout";
import { NotFound } from "./components/NotFound";
import { AssistantPage } from "./features/assistant/AssistantPage";
import { TripDetailPage } from "./features/bookings/TripDetailPage";
import { TripsPage } from "./features/bookings/TripsPage";
import { CheckoutPage } from "./features/checkout/CheckoutPage";
import { FlightsPage } from "./features/flights/FlightsPage";
import { HotelsPage } from "./features/hotels/HotelsPage";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<FlightsPage />} />
        <Route path="hotels" element={<HotelsPage />} />
        <Route path="checkout" element={<CheckoutPage />} />
        <Route path="trips" element={<TripsPage />} />
        <Route path="trips/:reference" element={<TripDetailPage />} />
        <Route path="assistant" element={<AssistantPage />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
