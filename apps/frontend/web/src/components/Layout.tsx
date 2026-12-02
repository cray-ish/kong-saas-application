import { NavLink, Outlet } from "react-router";

import { useAuth } from "../auth/AuthContext";
import { useTrip } from "../features/trip/TripContext";
import { money } from "../lib/format";

export function Layout() {
  const { user, ready, signIn, signUp, signOut } = useAuth();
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
            <NavLink to="/assistant">
              Ask Nest <span className="nav__tag">AI</span>
            </NavLink>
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
              ready && (
                <>
                  <button className="button" type="button" onClick={signIn}>
                    Sign in
                  </button>
                  <button className="button button--primary" type="button" onClick={signUp}>
                    Sign up
                  </button>
                </>
              )
            )}
          </div>
        </div>
      </header>
      <main className="container">
        <Outlet />
      </main>
      <footer className="footer">
        TripNest demo · prices in USD · sign-in by Keycloak, through Kong
      </footer>
    </div>
  );
}
