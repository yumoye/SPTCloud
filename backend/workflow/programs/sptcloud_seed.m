function seed = sptcloud_seed(params)
% Start the random numbers and return the seed, which repeats the same data on the same MATLAB release.
% AWS Batch gives each task a seed of its own. The time alone is not enough: two tasks that start
% together would make the same videos.
    if isfield(params, 'seed')
        seed = double(params.seed);
    else
        rng('shuffle');  % from the time
        seed = floor(rand * 2^32);
    end
    rng(seed, 'twister');
end
