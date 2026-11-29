import type { HotelOffer, RoomOffer } from "../../api/types";
import { money } from "../../lib/format";

interface Props {
  hotel: HotelOffer;
  selectedRoomId?: number;
  onSelect: (room: RoomOffer) => void;
}

export function HotelCard({ hotel, selectedRoomId, onSelect }: Props) {
  return (
    <article className="card hotel">
      <div className="hotel__head">
        <div>
          <h3>{hotel.name}</h3>
          <p className="muted">
            <span className="stars" aria-label={`${hotel.stars} stars`}>
              {"★".repeat(hotel.stars)}
            </span>{" "}
            · {hotel.address}
          </p>
        </div>
        <div className="rating" title="Guest rating">
          {hotel.rating}
        </div>
      </div>
      <ul className="chips">
        {hotel.amenities.slice(0, 6).map((a) => (
          <li key={a}>{a}</li>
        ))}
      </ul>
      <div className="rooms">
        {hotel.rooms.map((room) => (
          <div key={room.room_type_id} className={`room ${selectedRoomId === room.room_type_id ? "room--selected" : ""}`}>
            <div>
              <strong>{room.name}</strong>
              <small>
                {room.bed} · up to {room.capacity} guests
                {room.rooms_available <= 3 && <em> · only {room.rooms_available} left</em>}
              </small>
            </div>
            <div className="room__price">
              <strong>{money(room.total_price)}</strong>
              <small>
                {money(room.nightly_price)} / night · {hotel.nights} night{hotel.nights > 1 ? "s" : ""}
              </small>
            </div>
            <button className="button button--small" onClick={() => onSelect(room)}>
              {selectedRoomId === room.room_type_id ? "Selected" : "Choose"}
            </button>
          </div>
        ))}
      </div>
    </article>
  );
}
