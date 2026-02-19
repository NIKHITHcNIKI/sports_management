
CREATE DATABASE IF NOT EXISTS sports_db;
USE sports_db;

CREATE TABLE IF NOT EXISTS admin (
  id INT AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(100),
  password VARCHAR(100)
);

INSERT IGNORE INTO admin (username,password) VALUES ('admin','admin123');

CREATE TABLE IF NOT EXISTS students (
  id INT AUTO_INCREMENT PRIMARY KEY,
  student_id VARCHAR(100) NOT NULL UNIQUE,
  name VARCHAR(200),
  department VARCHAR(200),
  password VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS items (
  id INT AUTO_INCREMENT PRIMARY KEY,
  item_name VARCHAR(200),
  quantity INT DEFAULT 0,
  qr_code VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS borrow_records (
  id INT AUTO_INCREMENT PRIMARY KEY,
  student_id VARCHAR(100),
  item_id INT,
  borrow_date DATETIME DEFAULT CURRENT_TIMESTAMP,
  return_date DATETIME NULL,
  status VARCHAR(20) DEFAULT 'borrowed'
);
