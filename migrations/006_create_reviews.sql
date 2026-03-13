-- Migration 006: Create reviews table
-- Product reviews submitted by users, with FK constraints and uniqueness enforcement

CREATE TABLE reviews (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE ON UPDATE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE ON UPDATE CASCADE,
    rating INTEGER NOT NULL CHECK (rating >= 1 AND rating <= 5),
    review_text TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, product_id)
);

-- Index for efficient lookup of all reviews for a given product
CREATE INDEX idx_reviews_product_id ON reviews(product_id);

-- Index for efficient lookup of all reviews written by a given user
CREATE INDEX idx_reviews_user_id ON reviews(user_id);
