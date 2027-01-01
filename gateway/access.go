package main

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"github.com/google/uuid"
	"strconv"
	"strings"
	"sync"
	"time"
)

type sessions struct {
	key    []byte
	mu     sync.Mutex
	minute int64
	counts map[uuid.UUID]int
}

func (s *sessions) sign(payload string) string {
	mac := hmac.New(sha256.New, s.key)
	mac.Write([]byte("reader:" + payload))
	return hex.EncodeToString(mac.Sum(nil))
}

func (s *sessions) valid(token string, reader uuid.UUID) bool {
	parts := strings.Split(token, ".")
	if len(parts) != 3 || parts[0] != reader.String() {
		return false
	}
	expiry, err := strconv.ParseInt(parts[1], 10, 64)
	return err == nil && expiry > time.Now().Unix() && hmac.Equal([]byte(parts[2]), []byte(s.sign(parts[0]+"."+parts[1])))
}

func (s *sessions) admit(reader uuid.UUID) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	minute := time.Now().Unix() / 60
	if minute != s.minute {
		s.minute = minute
		s.counts = make(map[uuid.UUID]int)
	}
	s.counts[reader]++
	return s.counts[reader] <= 240
}
