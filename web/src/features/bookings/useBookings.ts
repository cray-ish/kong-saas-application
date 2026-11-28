import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { bookingsApi } from "../../api/endpoints";
import { useAuth } from "../../auth/AuthContext";

// Query keys include the user, so cached trips never leak between accounts.
export function useMyBookings() {
  const { user } = useAuth();
  return useQuery({ queryKey: ["bookings", user?.id], queryFn: bookingsApi.list, enabled: !!user });
}

export function useBooking(reference: string) {
  const { user } = useAuth();
  return useQuery({ queryKey: ["bookings", user?.id, reference], queryFn: () => bookingsApi.get(reference), enabled: !!user });
}

export function useCancelBooking() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: bookingsApi.cancel,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["bookings"] }),
  });
}
