CREATE TABLE wishes (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  kind       ENUM('deokdam','wish') NOT NULL,
  nickname   VARCHAR(12)  NOT NULL,
  affil      VARCHAR(16)  NOT NULL DEFAULT '',
  recipient  VARCHAR(16)  NOT NULL DEFAULT '',
  message    VARCHAR(140) NOT NULL,
  color      ENUM('red','gold','blue','green') NOT NULL DEFAULT 'red',
  pin_hash   VARCHAR(255) NULL,
  blessings  INT UNSIGNED NOT NULL DEFAULT 0,
  created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_kind_id (kind, id),
  KEY idx_blessings (blessings, id)
) DEFAULT CHARSET=utf8mb4;

CREATE TABLE replies (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  wish_id    BIGINT       NOT NULL,
  nickname   VARCHAR(12)  NOT NULL,
  body       VARCHAR(140) NOT NULL,
  pin_hash   VARCHAR(255) NULL,
  created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_wish (wish_id, id),
  CONSTRAINT fk_replies_wish FOREIGN KEY (wish_id) REFERENCES wishes(id) ON DELETE CASCADE
) DEFAULT CHARSET=utf8mb4;
