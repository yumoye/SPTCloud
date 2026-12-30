function [video, labels] = sptcloud_video(psfobj, sim)
% Simulate one video of particles in fractional Brownian motion, with its true labels.
% Adapted from SPTnet, (C) 2025-2026 Cheng Bi, Purdue University. See NOTICE.
    T = sim.Frames;
    dims = sim.Image_dims;
    numParticles = randi([sim.Min_particles, sim.Max_particles]);
    tracks = uniform_duration_and_present(T, numParticles, min(2, T), T);

    empty = cell(1, sim.Max_particles);
    labels = struct('traceposition', {empty}, 'Hlabel', {empty}, 'Clabel', {empty}, ...
        'photonlabel', {empty}, 'moleculeid', {empty}, 'duration', {empty});
    labels.bglabel = single(draw(sim.Bg_Range));
    labels.Perlinbglabel = single(0);
    if sim.Perlin_Bg_Range(1) >= 1
        labels.Perlinbglabel = single(draw(sim.Perlin_Bg_Range));
    end

    clean = zeros(dims, dims, T, 'single');
    for k = 1:numParticles
        frames = tracks(k).t0:tracks(k).t1;
        hurst = draw(sim.Hurst_Range);
        diffusion = draw(sim.D_Range);
        [x, y] = fractional_brownian_motion_generator_2D(hurst, numel(frames), diffusion);

        % The first position is at least 4 pixels away from the edge.
        limit = dims/2 - 4;
        psfobj.Xpos = nan(T, 1);
        psfobj.Ypos = nan(T, 1);
        psfobj.Zpos = zeros(T, 1);
        psfobj.Xpos(frames) = x + draw([-limit limit]);
        psfobj.Ypos(frames) = y + draw([-limit limit]);
        photons = draw(sim.Photon_Range);

        psfobj.precomputeParam();
        psfobj.genPupil();
        psfobj.genPSF();
        psfobj.scalePSF('normal');
        psf = psfobj.ScaledPSFs ./ sum(psfobj.Pupil.mag(:)) .* photons;
        psf(isnan(psf)) = 0;  % frames without this particle
        clean = clean + single(psf);

        labels.traceposition{k} = single([psfobj.Xpos, psfobj.Ypos]);
        labels.Hlabel{k} = single(hurst);
        labels.Clabel{k} = single(diffusion);
        labels.photonlabel{k} = single(photons);
        labels.moleculeid{k} = k;
        labels.duration{k} = numel(frames);
    end
    background = labels.bglabel + labels.Perlinbglabel * perlin_noise(dims);
    video = single(poissrnd(double(bsxfun(@plus, clean, background))));
end

function value = draw(range)
    value = unifrnd(range(1), range(2));
end

function [x, y] = fractional_brownian_motion_generator_2D(H, steps, C)
    covariancematrix = zeros(steps, steps);
    for t = 1:steps
        for s = 1:steps
            covariancematrix(t, s) = 0.5*(t^(2*H) + s^(2*H) - abs(t-s)^(2*H));
        end
    end
    L = chol(covariancematrix, 'lower');
    x = L*(sqrt(2*C)*randn(steps, 1));
    y = L*(sqrt(2*C)*randn(steps, 1));
end

function tracks = uniform_duration_and_present(T, numParticles, Lmin, Lmax)
% Draw uniform durations, and place the tracks so that every frame has a similar number of them.
    occ = zeros(1, T);
    tracks = struct('t0', cell(1, numParticles), 't1', cell(1, numParticles));
    durations = randi([Lmin Lmax], 1, numParticles);
    [~, order] = sort(durations, 'descend');  % longer tracks first
    for k = order
        L = durations(k);
        bestStarts = [];
        bestScore = inf;
        for t0 = 1:(T - L + 1)
            occ2 = occ;
            occ2(t0:t0+L-1) = occ2(t0:t0+L-1) + 1;
            score = sum((occ2 - mean(occ2)).^2);
            if score < bestScore - 1e-12
                bestScore = score;
                bestStarts = t0;
            elseif abs(score - bestScore) < 1e-12
                bestStarts(end+1) = t0; %#ok<AGROW>
            end
        end
        t0 = bestStarts(randi(numel(bestStarts)));
        occ(t0:t0+L-1) = occ(t0:t0+L-1) + 1;
        tracks(k).t0 = t0;
        tracks(k).t1 = t0 + L - 1;
    end
end
