import { Link } from "react-router";

import { EmptyState } from "./Feedback";

export function NotFound() {
  return (
    <EmptyState title="Page not found">
      <Link to="/">Search flights</Link>
    </EmptyState>
  );
}
