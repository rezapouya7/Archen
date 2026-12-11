<?php
/**
 * The base configuration for WordPress
 *
 * The wp-config.php creation script uses this file during the installation.
 * You don't have to use the web site, you can copy this file to "wp-config.php"
 * and fill in the values.
 *
 * This file contains the following configurations:
 *
 * * Database settings
 * * Secret keys
 * * Database table prefix
 * * Localized language
 * * ABSPATH
 *
 * @link https://wordpress.org/support/article/editing-wp-config-php/
 *
 * @package WordPress
 */

// ** Database settings - You can get this info from your web host ** //
/** The name of the database for WordPress */
define( 'DB_NAME', 'archenmo_wp_r3y3c' );

/** Database username */
define( 'DB_USER', 'archenmo_wp_nniua' );

/** Database password */
define( 'DB_PASSWORD', 'm^x&9T10Nd?UT70j' );

/** Database hostname */
define( 'DB_HOST', 'localhost:3306' );

/** Database charset to use in creating database tables. */
define( 'DB_CHARSET', 'utf8' );

/** The database collate type. Don't change this if in doubt. */
define( 'DB_COLLATE', '' );

/**#@+
 * Authentication unique keys and salts.
 *
 * Change these to different unique phrases! You can generate these using
 * the {@link https://api.wordpress.org/secret-key/1.1/salt/ WordPress.org secret-key service}.
 *
 * You can change these at any point in time to invalidate all existing cookies.
 * This will force all users to have to log in again.
 *
 * @since 2.6.0
 */
define('AUTH_KEY', '2Z7Y*Ksm#s/WL]Bx3W/%+_WLX3|2KZ2qFrB8rL2!#P9yVgyM~6#P&::3gaD*/3~9');
define('SECURE_AUTH_KEY', 'ollxc+jb:u6WF0xWReP~HMWqSJpK62HB5Sx]kRqEkKbNAiGwDKb+jzDpgGt5nV20');
define('LOGGED_IN_KEY', 'H)xm_hJZ8DMFqYBL60/xo044/M:)r+c1yD*RSUw5sET)hW77@y(ds8yla55_fs:O');
define('NONCE_KEY', 'Bj9e2iF+qM/[B1Tajys[MnP3Q@O(nHwx|*XF|~A_6lYL%V)HD-(tBDj8NxS&83Kj');
define('AUTH_SALT', 'T]utgYKB-woyu%M-gc%Ne3(*0+N1/r_Jn+jK_RCk1tKu;0H6ga1X~:%em]gP2J!K');
define('SECURE_AUTH_SALT', 'h!!3sW0hCA9wy-A9Zii|0PP3TMAH:T90V#qpPPAd]5w!/0LPq_yGA]7Hd3uTI[R9');
define('LOGGED_IN_SALT', '(bxKZ3zbzw(YZ8D#bK&v@yo/0O1&GK7r2E|AD4hOYZ:4*nwj7jnv7-%Bf]Ysp-8C');
define('NONCE_SALT', 'l-h0w[MU6c|-I)t!Ah@:oSmsKShyx@bTG~MKrY;RbUU1wNP%C7IzVuf*cSY!Q9*n');


/**#@-*/

/**
 * WordPress database table prefix.
 *
 * You can have multiple installations in one database if you give each
 * a unique prefix. Only numbers, letters, and underscores please!
 */
$table_prefix = 'QibLg_';

/* Add any custom values between this line and the "stop editing" line. */

define('WP_ALLOW_MULTISITE', true);
/**
 * For developers: WordPress debugging mode.
 *
 * Change this to true to enable the display of notices during development.
 * It is strongly recommended that plugin and theme developers use WP_DEBUG
 * in their development environments.
 *
 * For information on other constants that can be used for debugging,
 * visit the documentation.
 *
 * @link https://wordpress.org/support/article/debugging-in-wordpress/
 */
if ( ! defined( 'WP_DEBUG' ) ) {
	define( 'WP_DEBUG', false );
}

define( 'WP_MEMORY_LIMIT', '256M' );
/* That's all, stop editing! Happy publishing. */

/** Absolute path to the WordPress directory. */
if ( ! defined( 'ABSPATH' ) ) {
	define( 'ABSPATH', __DIR__ . '/' );
}

/** Sets up WordPress vars and included files. */
require_once ABSPATH . 'wp-settings.php';
