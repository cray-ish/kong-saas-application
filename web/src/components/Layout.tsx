import { NavLink, Outlet } from "react-router";

import { DEV_TRAVELERS, useAuth } from "../auth/AuthContext";
import { useTrip } from "../features/trip/TripContext";
import { money } from "../lib/format";

export function Layout() {
  const { user, signIn, signOut } = useAuth();
  const trip = useTrip();
  const items = (trip.flight ? 1 : 0) + (trip.stay ? 1 : 0);

  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar__inner">
          <NavLink to="/" className="brand" aria-label="TripNest home">
            <span className="brand__mark" aria-hidden>
              ✈
            </span>
            TripNest
          </NavLink>
          <nav className="nav">
            <NavLink to="/" end>
              Flights
            </NavLink>
            <NavLink to="/hotels">Hotels</NavLink>
            <NavLink to="/trips">My trips</NavLink>
          </nav>
          <div className="topbar__right">
            {items > 0 && (
              <NavLink to="/checkout" className="trip-pill">
                Trip · {items} item{items > 1 ? "s" : ""} · {money(trip.total)}
              </NavLink>
            )}
            {user ? (
              <div className="user">
                <span className="user__avatar" aria-hidden>
                  {user.name[0]}
                </span>
                <span className="user__name">{user.name}</span>
                <button className="link-button" onClick={signOut}>
                  Sign out
                </button>
              </div>
            ) : (
              <label className="signin">
                <span className="sr-only">Sign in as</span>
                <select value="" onChange={(e) => signIn(e.target.value)}>
                  <option value="" disabled>
                    Sign in as…
                  </option>
                  {DEV_TRAVELERS.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
        </div>
      </header>
      <main className="container">
        <Outlet />
      </main>
      <footer className="footer">
        TripNest demo · prices in USD · local dev sign-in (Keycloak comes next)
      </footer>
    </div>
  );
}
