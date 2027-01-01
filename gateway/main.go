// Command gateway accelerates exact fetches. All other requests use FastAPI.
package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"log"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"strings"
	"time"

	"github.com/google/uuid"
	"github.com/jackc/pgx/v5/pgconn"
	"github.com/jackc/pgx/v5/pgxpool"
)

type gateway struct {
	auth     *sessions
	queue    *dispatcher
	aliases  map[string]int
	fallback http.Handler
}
type request struct {
	Reader uuid.UUID `json:"reader_id"`
	Key    uuid.UUID `json:"request_id"`
	Topic  string    `json:"topic"`
	Band   string    `json:"band"`
	Safety string    `json:"safety"`
	Limit  int       `json:"limit"`
}

func (g gateway) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	if r.URL.Path != "/v1/fetch" || r.Method != "POST" || !strings.HasPrefix(r.Header.Get("Content-Type"), "application/json") {
		g.fallback.ServeHTTP(w, r)
		return
	}
	body, err := io.ReadAll(http.MaxBytesReader(w, r.Body, 8192))
	if err != nil {
		http.Error(w, "Request too large", 413)
		return
	}
	req := request{Limit: 10}
	dec := json.NewDecoder(bytes.NewReader(body))
	dec.DisallowUnknownFields()
	if bytes.Contains(body, []byte("null")) {
		r.Body = io.NopCloser(bytes.NewReader(body))
		g.fallback.ServeHTTP(w, r)
		return
	}
	if dec.Decode(&req) != nil || dec.Decode(&struct{}{}) != io.EOF || req.Key == uuid.Nil || req.Reader == uuid.Nil || req.Limit < 1 || req.Limit > 10 || (req.Band != "6-8" && req.Band != "9-12") || (req.Safety != "standard" && req.Safety != "strict") {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(422)
		json.NewEncoder(w).Encode(map[string]string{"detail": "Invalid request"})
		return
	}
	topic := g.aliases[strings.ToLower(strings.Join(strings.Fields(req.Topic), " "))]
	if !g.auth.valid(r.Header.Get("X-Reader-Token"), req.Reader) || topic == 0 || len(req.Topic) > 80 {
		r.Body = io.NopCloser(bytes.NewReader(body))
		g.fallback.ServeHTTP(w, r)
		return
	}
	if !g.auth.admit(req.Reader) {
		w.WriteHeader(429)
		json.NewEncoder(w).Encode(map[string]string{"detail": "Slow down"})
		return
	}
	band, risk := 1, 0
	if req.Band == "9-12" {
		band = 2
	}
	if req.Safety == "standard" {
		risk = 1
	}
	result, err := g.queue.fetch(r.Context(), req, topic, band, risk)
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("Content-Type", "application/json")
	if err != nil {
		status := 503
		var pg *pgconn.PgError
		if errors.As(err, &pg) {
			switch pg.Code {
			case "P0001":
				status = 409
			case "P0410":
				status = 410
			case "P0422":
				status = 422
			}
		}
		w.WriteHeader(status)
		json.NewEncoder(w).Encode(map[string]string{"detail": http.StatusText(status)})
		return
	}
	if bytes.Contains(result, []byte(`"empty"`)) && topic < 1000001 {
		r.Body = io.NopCloser(bytes.NewReader(body))
		g.fallback.ServeHTTP(w, r)
		return
	}
	w.Write(result)
}
func main() {
	upstream, err := url.Parse(os.Getenv("UPSTREAM"))
	if err != nil || upstream.Hostname() != "127.0.0.1" || upstream.Scheme != "http" {
		log.Fatal("Set UPSTREAM to a loopback API URL")
	}
	pool, err := pgxpool.New(context.Background(), os.Getenv("DATABASE_URL"))
	if err != nil {
		log.Fatal("Database configuration invalid")
	}
	defer pool.Close()
	aliases := map[string]int{}
	if err = json.Unmarshal([]byte(os.Getenv("TOPIC_ALIASES")), &aliases); err != nil || len(aliases) == 0 {
		log.Fatal("Missing TOPIC_ALIASES")
	}
	key := os.Getenv("ADIIVA_READER_SECRET")
	if len(key) < 32 {
		log.Fatal("Reader key missing")
	}
	server := http.Server{Addr: "127.0.0.1:" + os.Getenv("PORT"), Handler: gateway{&sessions{key: []byte(key)}, dispatch(context.Background(), pool), aliases, httputil.NewSingleHostReverseProxy(upstream)}, ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 15 * time.Second, WriteTimeout: 30 * time.Second}
	log.Fatal(server.ListenAndServe())
}
