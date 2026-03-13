-- Seed data: sample products for development
-- Note: "Free Sample Widget" has price = 0 (edge case)

INSERT INTO products (name, description, price, stock_quantity, category) VALUES
    ('Standard Widget', 'A reliable everyday widget', 19.99, 150, 'widgets'),
    ('Premium Widget', 'High-end widget with extra features', 49.99, 50, 'widgets'),
    ('Free Sample Widget', 'Complimentary demo widget', 0.00, 1000, 'samples'),
    ('Database Handbook', 'Guide to SQL best practices', 34.95, 75, 'books'),
    ('Migration Toolkit', 'Tools for database migrations', 99.00, 25, 'tools'),
    ('Backup Drive 1TB', 'External storage for backups', 79.50, 40, 'hardware');
