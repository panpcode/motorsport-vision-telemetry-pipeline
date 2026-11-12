package main

import (
	"testing"

	"github.com/twmb/franz-go/pkg/kgo"
)

func rec(topic string, partition int32, offset int64) *kgo.Record {
	return &kgo.Record{Topic: topic, Partition: partition, Offset: offset}
}

// A retried batch must get the same token (so ClickHouse drops the repeat),
// whatever order the records are in.
func TestBatchTokenSameForSameBatch(t *testing.T) {
	a := batchToken([]*kgo.Record{rec("tel", 0, 10), rec("tel", 0, 11), rec("cv", 1, 5)})
	b := batchToken([]*kgo.Record{rec("cv", 1, 5), rec("tel", 0, 11), rec("tel", 0, 10)})
	if a != b {
		t.Fatalf("same batch, different tokens: %q vs %q", a, b)
	}
	if a != "cv/1:5-5,tel/0:10-11" {
		t.Fatalf("unexpected token %q", a)
	}
}

// The next batch must get a different token, or ClickHouse would drop real data.
func TestBatchTokenDiffersForNextBatch(t *testing.T) {
	a := batchToken([]*kgo.Record{rec("tel", 0, 10), rec("tel", 0, 11)})
	b := batchToken([]*kgo.Record{rec("tel", 0, 12), rec("tel", 0, 13)})
	if a == b {
		t.Fatalf("different batches, same token %q", a)
	}
}
