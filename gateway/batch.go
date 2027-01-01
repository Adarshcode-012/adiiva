package main

import (
	"context"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
	"time"
)

const deliverySQL = "SELECT deliver($1,$2,$3,$4,$5,$6)"

type outcome struct {
	body []byte
	err  error
}
type pending struct {
	args []any
	done chan outcome
}
type dispatcher [4]chan pending

func dispatch(ctx context.Context, pool *pgxpool.Pool) *dispatcher {
	d := new(dispatcher)
	for i := range d {
		q := make(chan pending, 128)
		d[i] = q
		go func() {
			for {
				select {
				case <-ctx.Done():
					return
				case first := <-q:
					group := []pending{first}
					// Drain only work already queued. A lone reader never waits for a batch.
					for len(q) > 0 && len(group) < 16 {
						group = append(group, <-q)
					}
					flush(ctx, pool, group)
				}
			}
		}()
	}
	return d
}

func flush(parent context.Context, pool *pgxpool.Pool, items []pending) {
	ctx, cancel := context.WithTimeout(parent, 4*time.Second)
	defer cancel()
	if len(items) > 1 {
		batch := new(pgx.Batch)
		results := make([]outcome, len(items))
		for i, item := range items {
			batch.Queue(deliverySQL, item.args...).QueryRow(func(row pgx.Row) error { return row.Scan(&results[i].body) })
		}
		// SendBatch commits as a unit. A conflict must not poison unrelated receipts.
		if pool.SendBatch(ctx, batch).Close() == nil {
			for i, item := range items {
				item.done <- results[i]
			}
			return
		}
	}
	for _, item := range items {
		var result outcome
		result.err = pool.QueryRow(ctx, deliverySQL, item.args...).Scan(&result.body)
		item.done <- result
	}
}

func (d *dispatcher) fetch(ctx context.Context, req request, topic, band, risk int) ([]byte, error) {
	item := pending{[]any{req.Reader, req.Key, topic, band, risk, req.Limit}, make(chan outcome, 1)}
	select {
	case d[int(req.Reader[0])%len(d)] <- item:
	case <-ctx.Done():
		return nil, ctx.Err()
	}
	select {
	case result := <-item.done:
		return result.body, result.err
	case <-ctx.Done():
		return nil, ctx.Err()
	}
}
