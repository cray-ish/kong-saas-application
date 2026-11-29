import { useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";

import { flightsApi } from "../../api/endpoints";

interface Props {
  label: string;
  value: string;
  onChange: (iata: string) => void;
}

/** Text field with airport suggestions; the value is always an IATA code. */
export function AirportField({ label, value, onChange }: Props) {
  const id = useId();
  const [text, setText] = useState(value);
  const [open, setOpen] = useState(false);
  const query = text.trim();

  const { data: airports = [] } = useQuery({
    queryKey: ["airports", query.toLowerCase()],
    queryFn: () => flightsApi.airports(query),
    enabled: open && query.length >= 2,
    staleTime: Infinity,
  });

  return (
    <div className="field field--airport">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        value={text}
        autoComplete="off"
        placeholder="City or airport"
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
          if (/^[A-Za-z]{3}$/.test(e.target.value)) onChange(e.target.value.toUpperCase());
        }}
      />
      {open && airports.length > 0 && (
        <ul className="suggestions" role="listbox">
          {airports.map((a) => (
            <li key={a.iata}>
              <button
                type="button"
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => {
                  onChange(a.iata);
                  setText(a.iata);
                  setOpen(false);
                }}
              >
                <span className="suggestions__code">{a.iata}</span>
                <span>
                  {a.city}
                  <small>{a.name}</small>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
