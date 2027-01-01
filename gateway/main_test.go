package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"sort"
	"strconv"
	"sync"
	"testing"
	"time"

	"github.com/google/uuid"
	"github.com/jackc/pgx/v5/pgxpool"
)

func TestFallback(t *testing.T) {
	g := gateway{fallback: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(204) })}
	for _, path := range []string{"/", "/v1/generations", "/v1/research", "/v1/fetch"} {
		r := httptest.NewRequest("GET", path, nil)
		w := httptest.NewRecorder()
		g.ServeHTTP(w, r)
		if w.Code != 204 {
			t.Fatal(path, w.Code)
		}
	}
}

func TestValidation(t *testing.T) {
	g := gateway{fallback: http.NotFoundHandler()}
	for _, payload := range []string{"{}", "[]", "{", "{\"extra\":true}"} {
		r := httptest.NewRequest("POST", "/v1/fetch", bytes.NewBufferString(payload))
		r.Header.Set("Content-Type", "application/json")
		w := httptest.NewRecorder()
		g.ServeHTTP(w, r)
		if w.Code != 422 || !json.Valid(w.Body.Bytes()) {
			t.Fatal(payload, w.Code)
		}
	}
}

func TestLoad(t *testing.T) {
	dsn := os.Getenv("BENCH_DATABASE_URL")
	if dsn == "" {
		t.Skip("Use python -m scripts.gateway_bench to provision a disposable schema")
	}
	ctx := context.Background()
	pool, err := pgxpool.New(ctx, dsn)
	if err != nil {
		t.Fatal("Invalid pool")
	}
	defer pool.Close()
	testCtx, cancel := context.WithCancel(ctx)
	defer cancel()
	g := gateway{&sessions{key: []byte(uuid.NewString())}, dispatch(testCtx, pool), map[string]int{"venus": 1, "solar system": 2}, http.NotFoundHandler()}
	mixed := os.Getenv("BENCH_MIXED") == "1"
	if mixed {
		for i := 10; i < 1000; i++ {
			g.aliases[fmt.Sprint("topic ", i)] = i
		}
	}
	var mu sync.Mutex
	var serverTimes []float64
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		start := time.Now()
		g.ServeHTTP(w, r)
		mu.Lock()
		serverTimes = append(serverTimes, time.Since(start).Seconds()*1000)
		mu.Unlock()
	}))
	defer server.Close()
	tr := &http.Transport{MaxIdleConnsPerHost: 128, MaxConnsPerHost: 128}
	defer tr.CloseIdleConnections()
	client := &http.Client{Transport: tr, Timeout: 5 * time.Second}
	send := func(payload request) ([]byte, int) {
		body, _ := json.Marshal(payload)
		r, _ := http.NewRequest("POST", server.URL+"/v1/fetch", bytes.NewReader(body))
		r.Header.Set("Content-Type", "application/json")
		id := payload.Reader.String() + "." + strconv.FormatInt(time.Now().Unix()+3600, 10)
		r.Header.Set("X-Reader-Token", id+"."+g.auth.sign(id))
		response, err := client.Do(r)
		if err != nil {
			return nil, 0
		}
		defer response.Body.Close()
		raw, _ := io.ReadAll(response.Body)
		return raw, response.StatusCode
	}
	sample := request{uuid.New(), uuid.New(), "Venus", "6-8", "strict", 3}
	body, code := send(sample)
	if code != 200 {
		t.Fatal("First delivery", code, string(body))
	}
	if retry, code := send(sample); code != 200 || !bytes.Equal(body, retry) {
		t.Fatal("Receipt changed")
	}
	sample.Limit = 4
	if _, code := send(sample); code != 409 {
		t.Fatal("Expected conflict", code)
	}
	sample.Limit = 3
	if _, err = pool.Exec(ctx, "UPDATE claims SET active=false WHERE claim_id=1"); err != nil {
		t.Fatal(err)
	}
	if retry, code := send(sample); code != 200 || bytes.Equal(body, retry) {
		t.Fatal("Withdrawal failed")
	}
	if _, err = pool.Exec(ctx, "UPDATE claims SET active=true WHERE claim_id=1"); err != nil {
		t.Fatal(err)
	}
	if _, err = pool.Exec(ctx, "INSERT INTO revoked_handles VALUES (sha256(uuid_send($1::uuid)))", sample.Reader); err != nil {
		t.Fatal(err)
	}
	if _, code := send(sample); code != 410 {
		t.Fatal("Retired reader accepted", code)
	}
	sample.Reader = uuid.New()
	sample.Key = uuid.MustParse("00000000-0000-7000-8000-000000000001")
	if _, code := send(sample); code != 410 {
		t.Fatal("Expired key accepted", code)
	}
	var wg sync.WaitGroup
	for i := 0; i < 64; i++ {
		wg.Add(1)
		go func() { defer wg.Done(); send(request{uuid.New(), uuid.New(), "Venus", "6-8", "strict", 3}) }()
	}
	wg.Wait()
	rate, _ := strconv.Atoi(os.Getenv("BENCH_RATE"))
	seconds, _ := strconv.Atoi(os.Getenv("BENCH_SECONDS"))
	total := rate * seconds
	if total <= 0 || total > 500000 {
		t.Fatal("Invalid workload")
	}
	count := total/10 + 1
	limit := 3
	if mixed {
		count = 500
		limit = 10
	}
	readers := make([]uuid.UUID, count)
	for i := range readers {
		readers[i] = uuid.New()
	}
	if mixed {
		_, err = pool.Exec(ctx, "INSERT INTO reader_seen SELECT r,n FROM unnest($1::uuid[]) AS r CROSS JOIN generate_series(1,500) n", readers)
		if err != nil {
			t.Fatal(err)
		}
		t.Log("mixed: 990 topics, 500 readers, 500 initial claims each, limit 10")
	}
	mu.Lock()
	serverTimes = nil
	mu.Unlock()
	var errors, dupes, short int
	seen := map[string]bool{}
	var times []float64
	start := time.Now()
	for i := 0; i < total; i++ {
		due := start.Add(time.Duration(i) * time.Second / time.Duration(rate))
		if wait := time.Until(due); wait > 0 {
			time.Sleep(wait)
		}
		who := readers[i%len(readers)]
		topic := []string{"Venus", "Solar System"}[(i/len(readers))%2]
		band, safety := "6-8", "strict"
		if mixed {
			topic = fmt.Sprint("topic ", 10+((i%count)*37+i/count)%990)
			if i%2 == 1 {
				band = "9-12"
			}
			if i%4 < 2 {
				safety = "standard"
			}
		}
		wg.Add(1)
		go func() {
			defer wg.Done()
			raw, status := send(request{who, uuid.New(), topic, band, safety, limit})
			elapsed := time.Since(due).Seconds() * 1000
			var reply struct {
				Facts []struct {
					ID int `json:"claim_id"`
				} `json:"facts"`
			}
			err := json.Unmarshal(raw, &reply)
			mu.Lock()
			defer mu.Unlock()
			times = append(times, elapsed)
			if err != nil || status != 200 {
				errors++
				return
			}
			if len(reply.Facts) != limit {
				short++
			}
			for _, f := range reply.Facts {
				k := fmt.Sprint(who, "/", f.ID)
				if seen[k] {
					dupes++
				}
				seen[k] = true
			}
		}()
	}
	wg.Wait()
	duration := time.Since(start).Seconds()
	mu.Lock()
	defer mu.Unlock()
	if len(serverTimes) == 0 {
		t.Fatal("No responses")
	}
	pct := func(s []float64, q int) float64 { sort.Float64s(s); return s[(len(s)*q-1)/100] }
	t.Logf("target=%d requests=%d received=%d elapsed=%.3f successful/s=%.1f errors=%d short=%d duplicates=%d server_p50_ms=%.2f server_p95_ms=%.2f server_p99_ms=%.2f client_p99_ms=%.2f", rate, total, len(serverTimes), duration, float64(total-errors)/duration, errors, short, dupes, pct(serverTimes, 50), pct(serverTimes, 95), pct(serverTimes, 99), pct(times, 99))
	if errors+short+dupes != 0 || len(serverTimes) != total {
		t.Fatal("Delivery integrity failed")
	}
}
