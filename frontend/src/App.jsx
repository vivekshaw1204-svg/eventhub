
import { useEffect, useState } from "react";
import "./App.css";

const API = "http://127.0.0.1:8000";

function formatEventDate(value) {
    if (!value) return "Date to be announced";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return value;
    return date.toLocaleString("en-IN", {
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "numeric",
        minute: "2-digit",
    });
}

function categoryClass(category) {
    return (category || "event").toLowerCase().replace(/[^a-z0-9]+/g, "-");
}

function App() {
    const [page, setPage] = useState("login");
    const [token, setToken] = useState(localStorage.getItem("token") || "");
    const [user, setUser] = useState(null);
    const [events, setEvents] = useState([]);
    const [editingEvent, setEditingEvent] = useState(null);
    const [bookings, setBookings] = useState([]);
    const [search, setSearch] = useState("");
    const [startDate, setStartDate] = useState("");
    const [endDate, setEndDate] = useState("");
    const [minPrice, setMinPrice] = useState("");
    const [maxPrice, setMaxPrice] = useState("");
    const [message, setMessage] = useState("");
    const [loading, setLoading] = useState(false);

    const [name, setName] = useState("");
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");

    const [eventForm, setEventForm] = useState({
        event_code: "",
        name: "",
        venue: "",
        category: "",
        date_time: "",
        ticket_price: "",
        seats_available: ""
    });

    async function request(path, options = {}) {
        const response = await fetch(API + path, {
            ...options,
            headers: {
                "Content-Type": "application/json",
                ...(token ? { Authorization: `Bearer ${token}` } : {}),
                ...options.headers
            }
        });

        const data = await response.json().catch(() => ({}));

        if (!response.ok) {
            const detail = data.detail;

            throw new Error(
                typeof detail === "string"
                    ? detail
                    : Array.isArray(detail)
                        ? detail.map(item => item.msg).join(", ")
                        : "Something went wrong"
            );
        }


        return data;
    }

    async function register(e) {
        e.preventDefault();
        setLoading(true);
        setMessage("");

        try {
            await request("/api/auth/register", {
                method: "POST",
                body: JSON.stringify({ name, email, password })
            });

            setMessage("Registration successful! Please login.");
            setPage("login");
        } catch (error) {
            setMessage(error.message);
        } finally {
            setLoading(false);
        }
    }

    async function login(e) {
        e.preventDefault();
        setLoading(true);
        setMessage("");

        try {
            const form = new URLSearchParams();
            form.append("username", email);
            form.append("password", password);

            const response = await fetch(API + "/api/auth/login", {
                method: "POST",
                headers: {
                    "Content-Type": "application/x-www-form-urlencoded"
                },
                body: form
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.detail || "Login failed");
            }

            localStorage.setItem("token", data.access_token);
            setToken(data.access_token);
            setMessage("Login successful!");
        } catch (error) {
            setMessage(error.message);
        } finally {
            setLoading(false);
        }
    }

    async function loadUser() {
        try {
            const data = await request("/api/auth/me");
            setUser(data);
            setPage("events");
        } catch {
            logout();
        }
    }

    async function loadEvents() {
        try {
            const params = new URLSearchParams();

            if (search.trim()) params.set("search", search.trim());
            if (startDate) params.set("start_date", startDate);
            if (endDate) params.set("end_date", endDate);
            if (minPrice !== "") params.set("min_price", minPrice);
            if (maxPrice !== "") params.set("max_price", maxPrice);

            const query = params.toString();

            const data = await request(
                `/api/events${query ? `?${query}` : ""}`
            );

            setEvents(data);
        } catch (error) {
            setMessage(error.message);
        }
    }

    async function loadBookings() {
        try {
            const data = await request("/api/bookings");
            setBookings(data);
        } catch (error) {
            setMessage(error.message);
        }
    }

    async function bookEvent(eventCode) {
        const tickets = Number(
            window.prompt("How many tickets do you want to book?", "1")
        );

        if (!Number.isInteger(tickets) || tickets < 1) return;

        try {
            const data = await request("/api/bookings", {
                method: "POST",
                body: JSON.stringify({
                    event_code: eventCode,
                    tickets
                })
            });

            setMessage(`Booking successful! Total: ₹${data.total_price}`);
            loadEvents();
        } catch (error) {
            setMessage(error.message);
        }
    }

    async function cancelBooking(bookingId) {
        if (!window.confirm("Are you sure you want to cancel this booking?")) {
            return;
        }

        try {
            await request(`/api/bookings/${bookingId}`, {
                method: "DELETE"
            });

            setMessage("Booking cancelled successfully.");
            loadBookings();
            loadEvents();
        } catch (error) {
            setMessage(error.message);
        }
    }


    async function createEvent(e) {
        e.preventDefault();

        try {
            await request(
                editingEvent
                    ? `/api/events/${editingEvent}`
                    : "/api/events",
                {
                    method: editingEvent ? "PUT" : "POST",
                    body: JSON.stringify({
                        ...eventForm,
                        ticket_price: Number(eventForm.ticket_price),
                        seats_available: Number(eventForm.seats_available)
                    })
                }
            );

            setMessage(editingEvent ? "Event updated!" : "Event created!");
            setEditingEvent(null);

            setEventForm({
                event_code: "",
                name: "",
                venue: "",
                category: "",
                date_time: "",
                ticket_price: "",
                seats_available: ""
            });

            loadEvents();
        } catch (error) {
            setMessage(error.message);
        }
    }

    function startEdit(event) {
        setEditingEvent(event.event_code);

        setEventForm({
            event_code: event.event_code,
            name: event.name,
            venue: event.venue,
            category: event.category,
            date_time: event.date_time.slice(0, 16),
            ticket_price: event.ticket_price,
            seats_available: event.seats_available
        });
    }

    async function deleteEvent(eventCode) {
        if (!window.confirm("Delete this event?")) return;

        try {
            await request(`/api/events/${eventCode}`, {
                method: "DELETE"
            });

            setMessage("Event deleted successfully!");
            loadEvents();
        } catch (error) {
            setMessage(error.message);
        }
    }

    async function addSeats(eventCode) {
        const seats = Number(
            window.prompt("How many additional seats do you want to add?")
        );

        if (!Number.isInteger(seats) || seats <= 0) {
            setMessage("Please enter a valid seat quantity.");
            return;
        }

        try {
            const data = await request(
                `/api/events/${eventCode}/add-seats`,
                {
                    method: "POST",
                    body: JSON.stringify({ seats })
                }
            );

            setMessage(
                `Successfully added seats! Total available: ${data.seats_available}`
            );

            loadEvents();
        } catch (error) {
            setMessage(error.message);
        }
    }


    function logout() {
        localStorage.removeItem("token");
        setToken("");
        setUser(null);
        setPage("login");
    }

    useEffect(() => {
        if (token) loadUser();
    }, [token]);

    useEffect(() => {
        if (token && (page === "events" || page === "admin")) {
            loadEvents();
        }
        if (token && page === "bookings") {
            loadBookings();
        }
    }, [page, search, token, startDate, endDate, minPrice, maxPrice]);

    if (!token) {
        return (
            <div className="auth-page">
                <div className="auth-card">
                    <div className="brand">EVENT<span>HUB</span></div>
                    <p className="subtitle">Your next experience starts here.</p>

                    <div className="auth-tabs">
                        <button
                            className={page === "login" ? "active" : ""}
                            onClick={() => setPage("login")}
                        >
                            Login
                        </button>
                        <button
                            className={page === "register" ? "active" : ""}
                            onClick={() => setPage("register")}
                        >
                            Register
                        </button>
                    </div>

                    {page === "login" ? (
                        <form onSubmit={login}>
                            <h2>Welcome Back</h2>
                            <label>Email Address</label>
                            <input
                                type="email"
                                placeholder="Enter your email"
                                value={email}
                                onChange={(e) => setEmail(e.target.value)}
                                required
                            />

                            <label>Password</label>
                            <input
                                type="password"
                                placeholder="Enter your password"
                                value={password}
                                onChange={(e) => setPassword(e.target.value)}
                                required
                            />

                            <button className="primary-btn" disabled={loading}>
                                {loading ? "Please wait..." : "Login"}
                            </button>
                        </form>
                    ) : (
                        <form onSubmit={register}>
                            <h2>Create Account</h2>
                            <label>Full Name</label>
                            <input
                                placeholder="Your name"
                                value={name}
                                onChange={(e) => setName(e.target.value)}
                                required
                            />

                            <label>Email Address</label>
                            <input
                                type="email"
                                placeholder="Your email"
                                value={email}
                                onChange={(e) => setEmail(e.target.value)}
                                required
                            />

                            <label>Password</label>
                            <input
                                type="password"
                                placeholder="Create password"
                                value={password}
                                onChange={(e) => setPassword(e.target.value)}
                                required
                            />

                            <button className="primary-btn" disabled={loading}>
                                {loading ? "Please wait..." : "Create Account"}
                            </button>
                        </form>
                    )}

                    {message && (
                        <p className="message">
                            {typeof message === "string"
                                ? message
                                : JSON.stringify(message)}
                        </p>
                    )}
                </div>
            </div>
        );
    }

    return (
        <div className="app-layout">
            <aside className="sidebar">
                <div className="brand">EVENT<span>HUB</span></div>

                <p className="side-label">MENU</p>
                <button onClick={() => setPage("events")}>Explore Events</button>
                <button onClick={() => setPage("bookings")}>My Bookings</button>

                {user?.role === "admin" && (
                    <button onClick={() => setPage("admin")}>Admin Dashboard</button>
                )}

                <div className="sidebar-bottom">
                    <p>{user?.name || user?.email}</p>
                    <button onClick={logout}>Logout</button>
                </div>
            </aside>

            <main className="main-content">
                <header className="topbar">
                    <div>
                        <h2>Event Ticket Booking</h2>
                        <p>Discover events. Create memories.</p>
                    </div>
                    <div className="user-badge">
                        {user?.name || user?.email}
                    </div>
                </header>

                {message && (
                    <div className="message">
                        {message}
                        <button onClick={() => setMessage("")}>×</button>
                    </div>
                )}

                {page === "events" && (
                    <>
                        <section className="hero">
                            <div className="hero-copy">
                                <p className="eyebrow">DISCOVER EXPERIENCES</p>
                                <h1>Find your next<br /> unforgettable event.</h1>
                                <p>Explore events and book your tickets today.</p>
                            </div>
                            <div className="hero-aside" aria-label="Event discovery highlights">
                                <span className="hero-aside-kicker">YOUR NEXT PLAN STARTS HERE</span>
                                <strong>{events.length.toString().padStart(2, "0")}</strong>
                                <span>events to explore</span>
                                <div className="hero-live"><i /> Updated event listings</div>
                            </div>
                        </section>

                        <div className="section-heading">
                            <div>
                                <h2>Explore Events</h2>
                                <p>Find something exciting to attend.</p>
                            </div>
                            <input
                                className="search-input"
                                placeholder="Search events..."
                                value={search}
                                onChange={(e) => setSearch(e.target.value)}
                            />
                        </div>
                        <div className="filter-row">
                            <input
                                type="date"
                                value={startDate}
                                onChange={(e) => setStartDate(e.target.value)}
                                aria-label="Start date"
                            />

                            <input
                                type="date"
                                value={endDate}
                                onChange={(e) => setEndDate(e.target.value)}
                                aria-label="End date"
                            />

                            <input
                                type="number"
                                min="0"
                                placeholder="Minimum price"
                                value={minPrice}
                                onChange={(e) => setMinPrice(e.target.value)}
                            />

                            <input
                                type="number"
                                min="0"
                                placeholder="Maximum price"
                                value={maxPrice}
                                onChange={(e) => setMaxPrice(e.target.value)}
                            />

                            <button
                                type="button"
                                onClick={() => {
                                    setSearch("");
                                    setStartDate("");
                                    setEndDate("");
                                    setMinPrice("");
                                    setMaxPrice("");
                                }}
                            >
                                Clear Filters
                            </button>
                        </div>

                        <div className="event-grid">
                            {events.map((event) => (
                                <div className="event-card" key={event.id}>
                                    <div className={`event-cover cover-${categoryClass(event.category)}`}>
                                        <span>{event.category}</span>
                                        <small className="cover-mark">EVENT / EXPERIENCE</small>
                                    </div>
                                    <div className="event-info">
                                        <h3>{event.name}</h3>
                                        <p>📍 {event.venue}</p>
                                        <p>📅 {formatEventDate(event.date_time)}</p>
                                        <div className="event-footer">
                                            <div>
                                                <strong>₹{event.ticket_price}</strong>
                                                <small>{event.seats_available} seats left</small>
                                            </div>
                                            <button
                                                onClick={() => bookEvent(event.event_code)}
                                                disabled={event.seats_available < 1}
                                            >
                                                Book Now
                                            </button>
                                        </div>
                                    </div>
                                </div>
                            ))}
                            {events.length === 0 && <p>No events found.</p>}
                        </div>
                    </>
                )}

                {page === "bookings" && (
                    <section>
                        <div className="section-heading">
                            <div>
                                <h2>My Bookings</h2>
                                <p>Manage your event reservations.</p>
                            </div>
                        </div>

                        <div className="booking-list">
                            {bookings.map((booking) => (
                                <div className="booking-card" key={booking.booking_id}>
                                    <div>
                                        <h3>{booking.event_name}</h3>
                                        <p>Event Code: {booking.event_code}</p>
                                        <p>Tickets: {booking.tickets}</p>
                                        <p>Total: ₹{booking.total_price}</p>
                                        <span className={`status ${booking.status}`}>
                      {booking.status}
                    </span>
                                    </div>
                                    {booking.status === "confirmed" && (
                                        <button
                                            className="cancel-btn"
                                            onClick={() => cancelBooking(booking.booking_id)}
                                        >
                                            Cancel Booking
                                        </button>
                                    )}
                                </div>
                            ))}
                            {bookings.length === 0 && <p>You have no bookings yet.</p>}
                        </div>
                    </section>
                )}


                {page === "admin" && user?.role === "admin" && (
                    <section>
                        <h2>Admin Dashboard</h2>
                        <p>Manage all events.</p>

                        <form className="admin-form" onSubmit={createEvent}>
                            <h3>{editingEvent ? "Update Event" : "Create New Event"}</h3>

                            {[
                                ["event_code", "Event Code"],
                                ["name", "Event Name"],
                                ["venue", "Venue"],
                                ["category", "Category"]
                            ].map(([field, label]) => (
                                <label key={field}>
                                    {label}
                                    <input
                                        value={eventForm[field]}
                                        disabled={field === "event_code" && !!editingEvent}
                                        onChange={(e) =>
                                            setEventForm({
                                                ...eventForm,
                                                [field]: e.target.value
                                            })
                                        }
                                        required
                                    />
                                </label>
                            ))}

                            <label>
                                Date and Time
                                <input
                                    type="datetime-local"
                                    value={eventForm.date_time}
                                    onChange={(e) =>
                                        setEventForm({
                                            ...eventForm,
                                            date_time: e.target.value
                                        })
                                    }
                                    required
                                />
                            </label>

                            <label>
                                Ticket Price
                                <input
                                    type="number"
                                    min="0"
                                    value={eventForm.ticket_price}
                                    onChange={(e) =>
                                        setEventForm({
                                            ...eventForm,
                                            ticket_price: e.target.value
                                        })
                                    }
                                    required
                                />
                            </label>

                            <label>
                                Available Seats
                                <input
                                    type="number"
                                    min="1"
                                    value={eventForm.seats_available}
                                    onChange={(e) =>
                                        setEventForm({
                                            ...eventForm,
                                            seats_available: e.target.value
                                        })
                                    }
                                    required
                                />
                            </label>

                            <button className="primary-btn">
                                {editingEvent ? "Update Event" : "Create Event"}
                            </button>

                            {editingEvent && (
                                <button
                                    type="button"
                                    className="cancel-btn"
                                    onClick={() => {
                                        setEditingEvent(null);
                                        setEventForm({
                                            event_code: "",
                                            name: "",
                                            venue: "",
                                            category: "",
                                            date_time: "",
                                            ticket_price: "",
                                            seats_available: ""
                                        });
                                    }}
                                >
                                    Cancel Edit
                                </button>
                            )}
                        </form>

                        <h2>All Events</h2>

                        <div className="event-grid">
                            {events.map((event) => (
                                <div className="event-card" key={event.id}>
                                    <div className="event-info">
                                        <h3>{event.name}</h3>
                                        <p>Code: {event.event_code}</p>
                                        <p>Venue: {event.venue}</p>
                                        <p>Price: ₹{event.ticket_price}</p>
                                        <p>Seats: {event.seats_available}</p>


                                        <button onClick={() => startEdit(event)}>
                                            Edit
                                        </button>

                                        <button
                                            onClick={() => addSeats(event.event_code)}
                                        >
                                            Add Seats
                                        </button>

                                        <button
                                            className="cancel-btn"
                                            onClick={() => deleteEvent(event.event_code)}
                                        >
                                            Delete
                                        </button>

                                    </div>
                                </div>
                            ))}
                        </div>
                    </section>
                )}
            </main>
        </div>
    );
}

export default App;